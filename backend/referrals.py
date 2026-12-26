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
            acknowledged_at, external_reference, next_attempt"""


def audit(cur, cid, actor, event, **details):
    cur.execute("""INSERT INTO complaint_review_events
                   (event_id,complaint_id,actor_id,event,details) VALUES (%s,%s,%s,%s,%s)""",
                (uuid4(), cid, actor, event, Jsonb(details)))


def record(cur, cid, lock=False):
    current_record(cur, cid)
    cur.execute('SELECT * FROM complaints WHERE complaint_id=%s' + (' FOR UPDATE' if lock else ''), (cid,))
    return cur.fetchone()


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
            "mode": os.getenv("CP_MAIL_MODE", "capture"),
            "worker_enabled": os.getenv("CP_OUTBOX") == "1",
            "live_approved": os.getenv("CP_LIVE_APPROVED") == "yes",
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
        cur.execute("""UPDATE complaints SET category_state='disputed', category=NULL, updated_at=clock_timestamp()
            WHERE complaint_id=%s AND user_id=%s AND data_origin='resident_submission'
            AND category_state='suggested' AND status NOT IN ('resolved','rejected') RETURNING *""",
                    (cid, user['user_id']))
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, 'No editable suggestion.')
        audit(cur, cid, user['user_id'], 'disputed', detected=row['detected_category'])
        return row


class Decision(BaseModel):
    category: str | None = None
    council: str | None = None
    note: str = Field('', max_length=1000)
    updated_at: datetime


@router.post('/{cid}/confirm')
def confirm(cid: UUID, change: Decision, user=Depends(officer)):
    if (change.category is None and change.council is None or
            change.category is not None and change.category not in CATEGORIES or
            change.council not in (None, 'MBPP', 'MBSP')):
        raise HTTPException(422, 'Select a supported category or council.')
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        row = record(cur, cid, True)
        require(row['updated_at'] == change.updated_at, 'Record changed. Reload first.')
        require(row['status'] != 'rejected', 'Rejected complaint.')
        cur.execute("SELECT 1 FROM council_referrals WHERE complaint_id=%s", (cid,))
        require(not cur.fetchone(), 'Referral already approved. The reviewed assignment is locked.')
        cur.execute("""UPDATE complaints SET category=coalesce(%s,category),
                       category_state=CASE WHEN %s THEN 'confirmed' ELSE category_state END,
                       council=coalesce(%s,council), council_confirmed=council_confirmed OR %s,
                       updated_at=clock_timestamp() WHERE complaint_id=%s RETURNING *""",
                    (change.category, bool(change.category), change.council, bool(change.council), cid))
        new = cur.fetchone()
        audit(cur, cid, user['user_id'], 'confirmed', before_category=row['category'],
              category=new['category'], before_council=row['council'], council=new['council'],
              note=change.note)
        return new


@router.get('/{cid}/history')
def history(cid: UUID, response: Response, user=Depends(officer)):
    response.headers.update(NO_CACHE)
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        current_record(cur, cid)
        cur.execute(f"SELECT {PUBLIC} FROM council_referrals WHERE complaint_id=%s", (cid,))
        referral = cur.fetchone()
        cur.execute("""SELECT e.event,e.occurred_at,e.details,u.full_name AS actor FROM complaint_review_events e
                       JOIN users u ON u.user_id=e.actor_id WHERE complaint_id=%s ORDER BY occurred_at DESC""", (cid,))
        return {'referral': referral, 'events': cur.fetchall()}


@router.get('/referrals')
def list_referrals(response: Response, user=Depends(officer)):
    response.headers.update(NO_CACHE)
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        cur.execute(f"SELECT complaint_id,{PUBLIC} FROM council_referrals ORDER BY approved_at DESC")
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
        row = record(cur, cid)
        result = saved_snapshot(cur, cid)
    try:
        image, _ = attachment(row)
    except HTTPException:
        image = None
    return Response(render_pdf(row, result, image), media_type='application/pdf',
                    headers={**NO_CACHE, 'Content-Disposition': f'attachment; filename="CivicPulse-{cid}.pdf"'})


def transport(row, dbname):
    if os.getenv('CP_MAIL_MODE', 'capture') != 'smtp':
        return 'capture', 'system@civicpulse.invalid', row['council'].lower() + '@capture.invalid'
    require(not row['is_demo'] and row['data_origin'] == 'resident_submission'
            and os.getenv('CP_DEMO') != '1' and dbname == os.getenv('CP_LIVE_DATABASE')
            and not dbname.startswith(('civicpulse_demo', 'civicpulse_phase6_test_')),
            'Live mail is prohibited for this environment.')
    council = row['council']
    recipient = os.getenv('CP_' + council + '_TO', '')
    try:
        _, _, _, _, sender = smtp_config()
    except (ValueError, TypeError):
        raise HTTPException(409, 'Gmail SMTP is not configured.') from None
    require(os.getenv('CP_LIVE_APPROVED') == 'yes' and
            os.getenv('CP_' + council + '_VERIFIED') == 'yes' and
            re.fullmatch(r'[\w.+-]+@' + council.lower() + r'\.gov\.my', recipient) and
            re.fullmatch(r'[\w.+-]+@[\w.-]+', sender), 'Live delivery is not configured and approved.')
    return 'smtp', sender, recipient


def prepare(cur, row):
    cid = row['complaint_id']
    require(row['status'] in ('submitted','under_review','in_progress'), 'Active complaint required.')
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
    cur.execute("SELECT 1 FROM council_referrals WHERE complaint_id=%s", (cid,))
    require(not cur.fetchone(), 'Already referred.')
    result = saved_snapshot(cur, cid)
    require(not result['_snapshot']['outdated'] and result.get('smart_priority', {}).get('level'),
            'Analyse again before approval.')
    mode, sender, recipient = transport(row, cur.connection.info.dbname)
    image, media = attachment(row)
    msg = EmailMessage(policy=SMTP)
    msg['From'], msg['To'] = sender, recipient
    msg['Subject'] = f"CivicPulse municipal referral | {row['council']} | {cid}"
    msg['Message-ID'] = f"<{cid}@{sender.split('@')[1]}>"
    body = referral_body(row, findings(result), owner, photo=bool(image))
    msg.set_content(body)
    preview = dict(mode=mode, sender=sender, recipient=recipient, subject=str(msg['Subject']), body=body,
                   photograph=bool(image))
    preview['approval'] = hashlib.sha256(str(preview).encode() + (image or b'')).hexdigest()
    return preview, msg, image, media, result


@router.get('/{cid}/preview')
def preview(cid: UUID, response: Response, user=Depends(officer)):
    response.headers.update(NO_CACHE)
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        return prepare(cur, record(cur, cid))[0]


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
    cur.execute("""INSERT INTO council_referrals
        (complaint_id, approved_by, analysis_at, council, mode, recipient, message)
        VALUES (%s,%s,%s,%s,%s,%s,%s)""", (cid, user['user_id'], result['_snapshot']['saved_at'],
        row['council'], preview['mode'], preview['recipient'], msg.as_bytes()))
    audit(cur, cid, user['user_id'], 'approved', council=row['council'], mode=preview['mode'],
          note=update.referral_note)


class Tracking(BaseModel):
    reference: str | None = Field(None, max_length=150)
    note: str = Field('', max_length=1000)
    acknowledged: bool = False


@router.post('/{cid}/tracking')
def tracking(cid: UUID, change: Tracking, user=Depends(officer)):
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        current_record(cur, cid)
        cur.execute("""UPDATE council_referrals SET external_reference=coalesce(%s,external_reference),
                     acknowledged_at=CASE WHEN %s THEN coalesce(acknowledged_at,now()) ELSE acknowledged_at END
                     WHERE complaint_id=%s AND delivery IN ('captured','sent') RETURNING mode""",
                    (change.reference, change.acknowledged, cid))
        require(cur.fetchone(), 'No completed delivery.')
        audit(cur, cid, user['user_id'], 'tracking', **change.model_dump())
        return {'ok': True}


@router.post('/{cid}/retry')
def retry(cid: UUID, user=Depends(officer)):
    with get_connection() as db, db.cursor(row_factory=dict_row) as cur:
        current_record(cur, cid)
        cur.execute("""UPDATE council_referrals SET delivery='queued', next_attempt=now()
                     WHERE complaint_id=%s AND delivery='failed' AND attempts<%s RETURNING attempts""",
                    (cid, MAX_ATTEMPTS))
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
                       AND next_attempt<=now() AND attempts<%s ORDER BY approved_at LIMIT 1
                       FOR UPDATE SKIP LOCKED""", (MAX_ATTEMPTS,))
        job = cur.fetchone()
        if not job:
            return False
        cid = job['complaint_id']
        cur.execute("""UPDATE council_referrals SET delivery='sending', attempts=attempts+1,
                       next_attempt=now()+interval '5 minutes' WHERE complaint_id=%s""", (cid,))
        audit(cur, cid, job['approved_by'], 'sending', attempt=job['attempts']+1)
        dbname = db.info.dbname
        current = record(cur, cid)
    error = None
    try:
        mode, sender, recipient = transport(current, dbname)
        require(mode == job['mode'] and recipient == job['recipient'] and current['sharing_consent_at']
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
