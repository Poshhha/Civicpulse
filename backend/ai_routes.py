"""Read-only officer intelligence and hotspot endpoints."""
from uuid import UUID
from datetime import datetime, timedelta, timezone
import logging
import psycopg
from psycopg.rows import dict_row
from fastapi import APIRouter, Depends, HTTPException, Query
from backend.auth import require_role
from backend.governance import officer_scope
from backend.database import get_connection
from complaint_intelligence.pattern_finder.features import load_config

PATTERN_WINDOW = timedelta(hours=load_config()['max_hours'])

router = APIRouter(prefix='/api/intelligence', tags=['Officer AI'])
officer = require_role('officer')
logger = logging.getLogger(__name__)
LOCATION_FIELDS = 'complaint_id, category, latitude, longitude, region, status, data_origin, created_at, resolved_at'
FIELDS = LOCATION_FIELDS + ', title, description, image_path'
LIVE = "data_origin IN ('resident_submission', 'municipal_record')"
OFFICER_ANALYSABLE = "data_origin IN ('resident_submission', 'municipal_record', 'synthetic')"
SYNTHETIC_ONLY = "data_origin = 'synthetic'"

@router.get('/complaints/{complaint_id}')
def complaint_intelligence(complaint_id: UUID, current_user: dict = Depends(officer)):
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(f'SELECT {FIELDS}, CURRENT_TIMESTAMP AS live_at FROM public.complaints WHERE complaint_id = %s AND council = %s AND {OFFICER_ANALYSABLE}', (complaint_id, officer_scope(current_user)))
                current = cur.fetchone()
                if current is None:
                    raise HTTPException(404, 'Complaint not found.')
                live_at = current.pop('live_at')
                is_synthetic = current.get('data_origin') == 'synthetic'
                if not is_synthetic:
                    cur.execute("SELECT to_regclass('public.complaint_messages') IS NOT NULL AS enabled")
                    if cur.fetchone()['enabled']:
                        cur.execute("""SELECT cm.message_id, cm.message_text, cm.attachment_path
                            FROM public.complaint_messages cm JOIN public.complaints c ON c.complaint_id = cm.complaint_id
                            WHERE cm.complaint_id = %s AND cm.sender_id = c.user_id AND c.council = %s
                            ORDER BY cm.created_at DESC, cm.message_id DESC LIMIT 20""", (complaint_id, officer_scope(current_user)))
                        followups = cur.fetchall()
                        text = '\n'.join(m['message_text'] for m in reversed(followups) if m['message_text'])[-10000:]
                        if text:
                            current['description'] = (current.get('description') or '') + '\n\nResident follow-up information:\n' + text
                        for m in followups:
                            if m['attachment_path'] and m['attachment_path'].rsplit('/',1)[-1].rsplit('.',1)[0] == str(m['message_id']):
                                current['supplemental_image_path'] = m['attachment_path']
                                break
                candidate_filter = SYNTHETIC_ONLY if is_synthetic else LIVE
                end = min(live_at, current['created_at'] + PATTERN_WINDOW)
                start = current['created_at'] - timedelta(days=365)
                if current['latitude'] is None or current['longitude'] is None:
                    candidates = []
                else:
                    # Conservative Penang bounding box. The model and recurrence
                    # detector still enforce their own exact haversine distances.
                    cur.execute(f'''SELECT {LOCATION_FIELDS}, description FROM public.complaints
                        WHERE {candidate_filter} AND council = %s AND status <> 'rejected' AND complaint_id <> %s
                        AND created_at <= %s AND (created_at >= %s OR resolved_at >= %s)
                        AND abs(latitude - %s) <= 0.0023 AND abs(longitude - %s) <= 0.0023
                        ORDER BY created_at DESC''',
                        (officer_scope(current_user), complaint_id, end, start, start, current['latitude'], current['longitude']))
                    candidates = cur.fetchall()
    except psycopg.Error:
        logger.exception('Intelligence database query failed')
        raise HTTPException(500, 'Unable to retrieve intelligence data.')
    from backend.ai_service import analyse
    from backend.ai_service import attempt
    from backend.reports import findings

    def local_radar():
        if current.get('data_origin') == 'synthetic':
            return {
                'status': 'not_applicable',
                'data_origin': 'synthetic',
                'reason': 'Synthetic/demo complaints are excluded from live operational Risk Radar hotspots.',
            }
        if current['latitude'] is None or current['longitude'] is None or not current['category']:
            return {'status': 'insufficient_evidence'}
        if current['created_at'] < live_at - timedelta(days=30):
            return {'status': 'outside_window'}
        scan = hotspots(30, current_user)
        cluster = next((h for h in scan['hotspots'] if str(complaint_id) in h['complaint_ids']), None)
        return {'status': 'cluster' if cluster else 'no_cluster', 'hotspot': cluster,
                'as_of': scan['as_of'], 'window_days': 30}

    result = analyse(current, candidates, live_at=live_at)
    result['jurisdiction_scope'] = officer_scope(current_user)
    result['risk_radar'] = attempt('Civic Risk Radar', local_radar)
    result['summary'] = findings(result)
    return result

@router.get('/hotspots')
def hotspots(window_days: int = Query(30, ge=1, le=365), current_user: dict = Depends(officer)):
    now = datetime.now(timezone.utc)
    try:
        with get_connection() as conn:
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(f'''SELECT {LOCATION_FIELDS} FROM public.complaints WHERE {LIVE} AND council = %s
                    AND created_at >= %s AND created_at <= %s''', (officer_scope(current_user), now-timedelta(days=window_days), now))
                rows = cur.fetchall()
    except psycopg.Error:
        logger.exception('Radar database query failed')
        raise HTTPException(500, 'Unable to retrieve radar data.')
    from backend.ai_service import radar
    return radar(rows, window_days=window_days, as_of=now)
