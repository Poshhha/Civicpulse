"""Officer approval, frozen MIME outbox, and local-only capture by default."""
import hashlib
import os
import re
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from backend.auth import require_role
from backend.governance import officer_scope
from backend.routing import recommend_department, valid_capture_recipient
from backend.privacy import is_identity_protected
from backend.privacy import mask_complaint_for_role
from backend.database import get_connection
from backend.officer_workspace import current_record, read_photo, saved_snapshot, NO_CACHE
from backend.reports import render_pdf, findings
from backend.mail_utils import (referral_body, smtp_config, open_gmail, close_safely,
                                authenticate_only, check_frozen_sender)
from complaint_intelligence.pattern_finder.features import CATEGORIES

router = APIRouter(prefix='/api/review', tags=['Investigation'])
officer = require_role('officer')
ROOT = Path(__file__).resolve().parents[1]
MAX_ATTEMPTS = 3
PUBLIC = """council, mode, approved_at, delivery, attempts, last_error, delivered_at,
            acknowledged_at, external_reference, next_attempt, governance_scoped, department_code, department_name"""


def audit(cur, cid, actor, event, **details):
    cur.execute("""INSERT INTO complaint_review_events
                   (event_id,complaint_id,actor_id,event,details) VALUES (%s,%s,%s,%s,%s)""",
                (uuid4(), cid, actor, event, Jsonb(details)))


def record(cur, cid, lock=False, *, council):
    # The background worker supplies the frozen job's council; HTTP callers
    # supply their authenticated council.
    cur.execute("SELECT * FROM complaints WHERE complaint_id=%s AND council=%s AND data_origin IN ('resident_submission','municipal_record','synthetic')" + (' FOR UPDATE' if lock else ''), (cid, council))
    row = cur.fetchone()
    if not row:
        raise HTTPException(404, 'Complaint not found.')
    return row


def require(condition, reason):
    if not condition:
        raise HTTPException(409, reason)


@router.get('/mail/settings/status')
def mail_status(response: Response, user=Depends(officer)):
    response.headers.update(NO_CACHE)
    try:
        _, _, _, _, sender = smtp_config()
        configured = True
    except (ValueError, TypeError):
        sender, configured = None, False
    return {"configured": configured, "sender": sender,
            "mode": "smtp",
            "worker_enabled": os.getenv("CP_OUTBOX") == "1",
            "live_approved": configured and os.getenv("CP_DEMO") != "1",
            "demo": os.getenv("CP_DEMO") == "1"}


@router.post('/mail/settings/test')
def test_mail_connection(response: Response, user=Depends(officer)):
    response.headers.update(NO_CACHE)
    require(os.getenv("CP_DEMO") != "1", "Use the operational server to test SMTP credentials.")
    try:
        authenticate_only()
    except (ValueError, TypeError):
        raise HTTPException(409, "Set Gmail SMTP credentials on the backend first.") from None
    except smtplib.SMTPAuthenticationError:
        raise HTTPException(400, "Gmail rejected authentication. Check the app password.") from None
    except (OSError, smtplib.SMTPException):
        raise HTTPException(503, "Gmail SMTP connection failed.") from None
    return {"authenticated": True, "email_sent": False}


@router.post('/{cid}/dispute')
def dispute(cid: UUID, user=Depends(require_role('resident'))):
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute("""UPDATE complaints SET category_state='disputed', category=NULL, department_code=NULL, updated_at=clock_timestamp()
            WHERE complaint_id=%s AND user_id=%s AND data_origin='resident_submission'
            AND category_state='suggested' AND status NOT IN ('resolved','rejected') AND NOT EXISTS (SELECT 1 FROM council_referrals WHERE complaint_id=complaints.complaint_id) RETURNING *""",
                    (cid, user['user_id']))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, 'No editable suggestion.')
        audit(cur, cid, user['user_id'], 'disputed', detected=row['detected_category'])
        return mask_complaint_for_role(row, user["role"])


class Decision(BaseModel):
    category: str | None = None
    council: str | None = None
    department_code: str | None = Field(None, max_length=40)
    note: str = Field('', max_length=1000)
    updated_at: datetime


@router.post('/{cid}/confirm')
def confirm(cid: UUID, change: Decision, user=Depends(officer)):
    if (change.category is None and change.council is None and change.department_code is None or
            change.category is not None and change.category not in CATEGORIES or
            change.council not in (None, 'MBPP', 'MBSP')):
        raise HTTPException(422, 'Select a supported category or council.')
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        if change.council is not None and change.council != officer_scope(user):
            raise HTTPException(403, "Officers cannot transfer complaints to another council.")
        row = record(cur, cid, True, council=officer_scope(user))
        require(row['updated_at'] == change.updated_at, 'Record changed. Reload first.')
        require(row['status'] != 'rejected', 'Rejected complaint.')
        cur.execute("SELECT mode,delivery FROM council_referrals WHERE complaint_id=%s", (cid,))
        require(not cur.fetchone(), 'Referral already approved. The reviewed assignment is locked.')
        if change.department_code is not None:
            cur.execute("SELECT 1 FROM civic_departments WHERE council=%s AND code=%s AND active",
                        (officer_scope(user),change.department_code))
            require(cur.fetchone(), 'Select an active department in your council.')
        department = change.department_code
        if department is None and (change.category is None or change.category == row['category']):
            department = row.get('department_code')
        cur.execute("""UPDATE complaints SET department_code=%s,category=coalesce(%s,category),
                       category_state=CASE WHEN %s THEN 'confirmed' ELSE category_state END,
                       council=coalesce(%s,council), council_confirmed=council_confirmed OR %s,
                       updated_at=clock_timestamp() WHERE complaint_id=%s RETURNING *""",
                    (department,change.category, bool(change.category), change.council, bool(change.council), cid))
        new = cur.fetchone()
        audit(cur, cid, user['user_id'], 'confirmed', before_category=row['category'],
              category=new['category'], before_council=row['council'], council=new['council'],
              before_department=row.get("department_code"), department=new.get("department_code"), note=change.note)
        return mask_complaint_for_role(new, user["role"])


@router.get('/{cid}/routing')
def routing(cid: UUID, response: Response, user=Depends(officer)):
    response.headers.update(NO_CACHE)
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        row=record(cur,cid,council=officer_scope(user))
        cur.execute("""SELECT code,name_en,name_ms,capture_recipient,gmail_recipient,active FROM civic_departments
            WHERE council=%s ORDER BY code""",(officer_scope(user),))
        return {'council':row['council'],'department_code':row.get('department_code'),
            'recommended_department':recommend_department(row.get('category') or row.get('detected_category')),
            'departments':cur.fetchall(),'prototype':True}


@router.get('/{cid}/history')
def history(cid: UUID, response: Response, user=Depends(officer)):
    response.headers.update(NO_CACHE)
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        current_record(cur, cid, council=officer_scope(user))
        cur.execute(f"SELECT {PUBLIC} FROM council_referrals WHERE complaint_id=%s", (cid,))
        referral = cur.fetchone()
        cur.execute("""SELECT e.event,e.occurred_at,e.details,
                       CASE WHEN u.role='resident' AND (c.reporting_mode IN ('identity_protected','anonymous') OR c.is_anonymous)
                         THEN 'Identity withheld' ELSE u.full_name END AS actor
                       FROM complaint_review_events e JOIN complaints c ON c.complaint_id=e.complaint_id
                       JOIN users u ON u.user_id=e.actor_id WHERE e.complaint_id=%s ORDER BY e.occurred_at DESC""", (cid,))
        return {'referral': referral, 'events': cur.fetchall()}


@router.get('/referrals')
def list_referrals(response: Response, user=Depends(officer)):
    response.headers.update(NO_CACHE)
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute(f"SELECT complaint_id,{PUBLIC} FROM council_referrals WHERE council=%s AND complaint_id IN (SELECT complaint_id FROM complaints WHERE council=%s) ORDER BY approved_at DESC", (officer_scope(user), officer_scope(user)))
        return cur.fetchall()


@router.get('/gmail-recipients')
def gmail_recipients(response: Response, user=Depends(officer)):
    response.headers.update(NO_CACHE)
    from backend.phase1_actions import get_gmail_recipient_config
    return get_gmail_recipient_config()


def attachment(row):
    if row['image_path']:
        return read_photo(row['complaint_id'], row['image_path'])
    return None, None


@router.get('/{cid}/report.pdf')
def download(cid: UUID, user=Depends(officer)):
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        row = record(cur, cid, council=officer_scope(user))
        result = saved_snapshot(cur, cid, officer_scope(user))
    try:
        image, _ = attachment(row)
    except HTTPException:
        image = None
    return Response(render_pdf(row, result, image), media_type='application/pdf',
                    headers={**NO_CACHE, 'Content-Disposition': f'attachment; filename="CivicPulse-{cid}.pdf"'})


def department_for(cur, row):
    cur.execute("""SELECT code,name_en,capture_recipient,gmail_recipient FROM civic_departments
        WHERE council=%s AND code=%s AND active""", (row['council'],row.get('department_code')))
    dept = cur.fetchone()
    require(dept and valid_capture_recipient(dept['capture_recipient']),
            'Confirm an active prototype department before referral.')
    return dept


def delivery_mode(dbname):
    return "capture" if (
        dbname.startswith("civicpulse_phase6_test_")
        and os.getenv("CP_MAIL_MODE") == "capture"
    ) else "smtp"


def transport(row, dbname, department=None):
    if delivery_mode(dbname) == "capture":
        require(
            not row.get("is_demo"),
            "Demo records cannot be sent externally."
        )
        recipient = (department or {}).get("capture_recipient") or ""
        require(
            valid_capture_recipient(recipient),
            "Configure a valid capture recipient."
        )
        return "capture", "civicpulse@capture.invalid", recipient

    require(os.getenv('CP_DEMO') != '1' and not row.get('is_demo'), 'Demo records cannot be sent externally.')
    recipient = (department or {}).get('gmail_recipient') or ''
    require(bool(re.fullmatch(r"[a-z0-9._+\-]+@gmail[.]com", recipient)), 'Configure the department Gmail address.')
    require(os.getenv('CP_OUTBOX') == '1', 'Enable CP_OUTBOX before sending.')
    try:
        _, _, _, _, sender = smtp_config()
    except (ValueError, TypeError):
        raise HTTPException(409, 'Configure Gmail SMTP credentials first.') from None
    return 'smtp', sender, recipient


def prepare(cur, row, *, manual=False):
    cid = row['complaint_id']
    require(row['status'] in ('submitted','under_review','awaiting_resident_response', 'in_progress'), 'Active complaint required.')
    require(row['category_state']=='confirmed' and row['category'] in CATEGORIES, 'Confirm the category.')
    require(row['council_confirmed'] and row['council'], 'Confirm council responsibility.')
    mode = (row.get('reporting_mode') or 'normal').lower()
    is_protected = mode in ('identity_protected', 'anonymous') or bool(row.get('is_anonymous')) or row.get('user_id') is None
    if is_protected:
        owner = {'full_name': 'Identity withheld', 'email': 'Not disclosed'}
    else:
        require(row['sharing_consent_at'], 'Resident consent required.')
        cur.execute('SELECT full_name,email FROM users WHERE user_id=%s AND role=%s', (row['user_id'],'resident'))
        owner = cur.fetchone()
        require(owner and owner['email'], 'Resident contact unavailable.')
    cur.execute("SELECT mode,delivery FROM council_referrals WHERE complaint_id=%s", (cid,))
    existing = cur.fetchone()
    require(not existing or (existing['mode']=='capture' and existing['delivery'] in ('queued','failed','captured')), 'Cancel the pending referral before preparing another email.')
    result = saved_snapshot(cur, cid, row["council"])
    require(not result['_snapshot']['outdated'] and result.get('smart_priority', {}).get('level'),
            'Analyse again before approval.')
    require(row["data_origin"] in ("resident_submission","municipal_record"), "Synthetic records cannot be referred.")
    dept = department_for(cur,row)
    if manual:
        require(os.getenv("CP_DEMO") != "1" and not row.get("is_demo"), "Demo records cannot be referred externally.")
        recipient = dept.get("gmail_recipient") or ""
        require(bool(re.fullmatch(r"[a-z0-9._+\-]+@gmail[.]com", recipient)), "Configure a department Gmail address in State Administration.")
        from backend.phase1_actions import get_gmail_account
        mode, sender = "gmail", get_gmail_account()
    else:
        mode, sender, recipient = transport(row, cur.connection.info.dbname,dept)
    image, media = attachment(row)
    msg = EmailMessage(policy=SMTP)
    msg['From'], msg['To'] = sender, recipient
    msg['Subject'] = f"CivicPulse municipal referral | {row['council']} | {cid}"
    msg['Message-ID'] = f"<{cid}@{sender.split('@')[1]}>"
    body = "Department: " + dept["name_en"] + " (" + dept["code"] + ")\n\n" + referral_body(row, findings(result), owner, photo=bool(image))
    msg.set_content(body)
    preview = dict(mode=mode, sender=sender, recipient=recipient, subject=str(msg['Subject']), body=body,
                   photograph=bool(image),department_code=dept["code"],department_name=dept["name_en"])
    preview['approval'] = hashlib.sha256(str(preview).encode() + (image or b'')).hexdigest()
    return preview, msg, image, media, result


@router.get('/{cid}/preview')
def preview(cid: UUID, response: Response, user=Depends(officer)):
    response.headers.update(NO_CACHE)
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        return prepare(cur, record(cur, cid, council=officer_scope(user)))[0]


@router.get('/{cid}/gmail-preview')
def gmail_preview(cid: UUID, response: Response, user=Depends(officer)):
    response.headers.update(NO_CACHE)
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        return prepare(cur, record(cur, cid, council=officer_scope(user)), manual=True)[0]


class GmailApproval(BaseModel):
    approval: str


@router.post('/{cid}/gmail-compose')
def gmail_compose(cid: UUID, change: GmailApproval, response: Response, user=Depends(officer)):
    response.headers.update(NO_CACHE)
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        row = record(cur, cid, lock=True, council=officer_scope(user))
        draft = prepare(cur, row, manual=True)[0]
        require(change.approval == draft['approval'], 'Review the latest email preview.')
        from urllib.parse import urlencode, quote
        url = "https://mail.google.com/mail/u/" + quote(draft["sender"], safe="") + "/?" + urlencode(dict(view="cm", fs="1", to=draft["recipient"], su=draft["subject"], body=draft["body"]), quote_via=quote)
        truncated = False
        audit(cur, cid, user['user_id'], 'gmail_draft_approved', council=row['council'], department=draft['department_code'])
        return {'url': url, 'truncated': truncated}


def enqueue(cur, row, user, update):
    preview, msg, image, media, result = prepare(cur, row)
    require(update.report_reviewed and update.approval == preview['approval'],
            'Review and approve the latest preview.')
    cid = row['complaint_id']
    msg.add_attachment(render_pdf(row, result, image), maintype='application', subtype='pdf',
                       filename=f'CivicPulse-{cid}.pdf')
    if image:
        msg.add_attachment(image, maintype='image', subtype=media.split('/')[1],
                           filename='photograph.'+media.split('/')[1])
    cur.execute("DELETE FROM council_referrals WHERE complaint_id=%s AND mode='capture' AND delivery IN ('queued','failed','captured')", (cid,))
    cur.execute("""INSERT INTO council_referrals
        (complaint_id, approved_by, analysis_at, council, mode, recipient, message, governance_scoped,department_code,department_name)
        VALUES (%s,%s,%s,%s,%s,%s,%s,TRUE,%s,%s)""", (cid, user['user_id'], result['_snapshot']['saved_at'],
        row['council'], preview['mode'], preview['recipient'], msg.as_bytes(),preview['department_code'],preview['department_name']))
    audit(cur, cid, user['user_id'], 'approved', council=row['council'], mode=preview['mode'], department=preview['department_code'],
          note=update.referral_note)


class Tracking(BaseModel):
    reference: str | None = Field(None, max_length=150)
    note: str = Field('', max_length=1000)
    acknowledged: bool = False


@router.post('/{cid}/tracking')
def tracking(cid: UUID, change: Tracking, user=Depends(officer)):
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        current_record(cur, cid, council=officer_scope(user))
        cur.execute("""UPDATE council_referrals SET external_reference=coalesce(%s,external_reference),
                     acknowledged_at=CASE WHEN %s THEN coalesce(acknowledged_at,now()) ELSE acknowledged_at END
                     WHERE complaint_id=%s AND delivery IN ('captured','sent') RETURNING mode""",
                    (change.reference, change.acknowledged, cid))
        require(cur.fetchone(), 'No completed delivery.')
        audit(cur, cid, user['user_id'], 'tracking', **change.model_dump())
        return {'ok': True}


@router.post('/{cid}/cancel')
def cancel(cid: UUID, user=Depends(officer)):
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        record(cur, cid, lock=True, council=officer_scope(user))
        cur.execute("""DELETE FROM council_referrals WHERE complaint_id=%s
            AND ((delivery='queued' AND attempts=0) OR
                 (mode='capture' AND delivery IN ('queued','failed','captured')))
            RETURNING mode,delivery,recipient""", (cid,))
        old = cur.fetchone()
        require(old, 'Only unsent or local capture referrals can be cancelled.')
        audit(cur, cid, user['user_id'], 'cancelled', **old)
        return {'ok': True}


@router.post('/{cid}/retry')
def retry(cid: UUID, user=Depends(officer)):
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        current_record(cur, cid, council=officer_scope(user))
        cur.execute("""UPDATE council_referrals SET delivery='queued', next_attempt=now()
                     WHERE complaint_id=%s AND governance_scoped AND department_code IS NOT NULL AND mode=%s AND delivery='failed' AND attempts<%s RETURNING attempts""",
                    (cid, delivery_mode(db.info.dbname), MAX_ATTEMPTS))
        require(cur.fetchone(), 'Retry unavailable or attempt limit reached.')
        audit(cur, cid, user['user_id'], 'retry')
        return {'ok': True}


class Uncertain(Exception):
    """The server may have accepted DATA. Never automatically replay."""


def deliver(job, sender):
    if job['mode'] == 'capture':
        folder = ROOT / '.cache' / 'mail'
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{job['complaint_id']}.eml"
        tmp = path.with_suffix('.tmp')
        tmp.write_bytes(job['message'])
        tmp.replace(path)
        return
    check_frozen_sender(job['message'], sender)
    client = open_gmail()
    try:
        try:
            client.sendmail(sender, [job['recipient']], bytes(job['message']))
        except smtplib.SMTPResponseException:
            raise
        except (OSError, smtplib.SMTPServerDisconnected) as exc:
            raise Uncertain from exc
    finally:
        close_safely(client)


def dispatch_one():
    """Claim once before network I/O. Never replay an abandoned SMTP transaction."""
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute("""UPDATE council_referrals SET delivery='uncertain', last_error='Interrupted delivery'
                       WHERE delivery='sending' AND next_attempt < now() RETURNING complaint_id,approved_by""")
        for abandoned in cur.fetchall():
            audit(cur, abandoned['complaint_id'], abandoned['approved_by'], 'uncertain')
        cur.execute("""SELECT * FROM council_referrals WHERE delivery IN ('queued','failed')
                       AND governance_scoped AND department_code IS NOT NULL
                       AND mode = %s AND next_attempt<=now() AND attempts<%s ORDER BY approved_at LIMIT 1
                       FOR UPDATE SKIP LOCKED""", (
                           delivery_mode(db.info.dbname),
                           MAX_ATTEMPTS,
                       ))
        job = cur.fetchone()
        if not job:
            return False
        cid = job['complaint_id']
        cur.execute("""UPDATE council_referrals SET delivery='sending', attempts=attempts+1,
                       next_attempt=now()+interval '5 minutes' WHERE complaint_id=%s""", (cid,))
        audit(cur, cid, job['approved_by'], 'sending', attempt=job['attempts']+1)
        dbname = db.info.dbname
    error = None
    try:
        with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
            current = record(cur, cid, council=job["council"])
            dept = department_for(cur,current)
        mode, sender, recipient = transport(current, dbname,dept)
        require(mode == job['mode'] and recipient == job['recipient'] and (current['sharing_consent_at'] or is_identity_protected(current))
                and current['data_origin'] in ('resident_submission','municipal_record')
                and dept['code']==job['department_code'] and dept['name_en']==job['department_name']
                and current['council'] == job['council'] and current['status']=='in_progress',
                'Eligibility changed.')
        deliver(job, sender)
        state = 'sent' if mode == 'smtp' else 'captured'
    except Uncertain:
        state, error = 'uncertain', 'Check provider acceptance before any further action.'
    except Exception as exc:
        state, error = 'failed', type(exc).__name__
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute("""UPDATE council_referrals SET delivery=%s,last_error=%s,
            delivered_at=CASE WHEN %s THEN clock_timestamp() END,
            next_attempt=CASE WHEN %s THEN now()+interval '2 minutes' END
            WHERE complaint_id=%s AND delivery='sending'""",
            (state, error, not error, state=='failed' and job['attempts']+1<MAX_ATTEMPTS, cid))
        audit(cur, cid, job['approved_by'], state, error=error)
    return True
