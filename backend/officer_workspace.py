"""Officer-only analysis snapshots, queue summaries and original complaint photos."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID
import csv
import io
import json
import logging
import statistics

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from backend.auth import require_role
from backend.governance import officer_scope
from backend.database import get_connection
from backend.ai_routes import PATTERN_WINDOW
from shared.analysis_version import ANALYSIS_SCHEMA_VERSION

router = APIRouter(prefix='/api/officer-workspace', tags=['Officer Workspace'])
officer = require_role('officer')
logger = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
LIVE = "data_origin IN ('resident_submission','municipal_record')"
OFFICER_ANALYSABLE = "data_origin IN ('resident_submission','municipal_record','synthetic')"
NO_CACHE = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'}
ACTIVE = {'submitted', 'under_review', 'awaiting_resident_response', 'in_progress'}


# Reuse one policy for detail, queue, overview, analytics and export. Use the
# query timestamp so an update during model inference is also detected.

CONTEXT_CHANGED = f"""(
    s.result->>'jurisdiction_scope' IS DISTINCT FROM c.council OR
    s.result->>'schema_version' IS DISTINCT FROM '{ANALYSIS_SCHEMA_VERSION}' OR EXISTS (
        SELECT 1 FROM public.complaints n
        WHERE n.complaint_id <> c.complaint_id
          AND n.council = c.council
          AND ((c.data_origin = 'synthetic' AND n.data_origin = 'synthetic') OR
              (c.data_origin <> 'synthetic' AND n.data_origin IN ('resident_submission','municipal_record')))
          AND n.updated_at > COALESCE((s.result->>'context_as_of')::timestamptz, s.saved_at)
          AND n.created_at <= CURRENT_TIMESTAMP
          AND n.created_at <= c.created_at + interval '{PATTERN_WINDOW.total_seconds()} seconds'
          AND (n.created_at >= c.created_at - interval '365 days'
               OR n.resolved_at >= c.created_at - interval '365 days')
          AND abs(n.latitude - c.latitude) <= 0.0023
          AND abs(n.longitude - c.longitude) <= 0.0023
          AND 2 * 6371000 * asin(sqrt(
              power(sin(radians(n.latitude - c.latitude)/2), 2) +
              cos(radians(c.latitude))*cos(radians(n.latitude)) *
              power(sin(radians(n.longitude - c.longitude)/2), 2)
          )) <= 250
    )
)"""
EXPIRED = """(c.status IN ('submitted','under_review','awaiting_resident_response', 'in_progress')
              AND s.saved_at <= CURRENT_TIMESTAMP - interval '24 hours')"""
STALE = f"""(s.record_updated_at <> c.updated_at OR {EXPIRED} OR {CONTEXT_CHANGED})"""


def snapshot_metadata(saved_at, record_updated_at, current_updated_at, *, context_changed=False, expired=False):
    changed = record_updated_at != current_updated_at
    return {'saved_at': saved_at, 'record_updated_at': record_updated_at,
            'record_changed': changed, 'context_changed': context_changed,
            'expired': expired, 'outdated': changed or context_changed or expired,
            'historical_snapshot': True}


def saved_snapshot(cur, complaint_id, council):
    cur.execute(f"""SELECT s.result, s.saved_at, s.record_updated_at, c.updated_at,
                          {CONTEXT_CHANGED} AS context_changed, {EXPIRED} AS expired
                   FROM public.complaint_ai_snapshots s
                   JOIN public.complaints c USING (complaint_id)
                   WHERE s.complaint_id=%s AND c.{OFFICER_ANALYSABLE}
                   AND c.council=%s AND s.result->>'jurisdiction_scope'=c.council""",
                (complaint_id, council))
    saved = cur.fetchone()
    if saved is None:
        raise HTTPException(404, 'No saved analysis yet. Use Analyse Complaint first.')
    metadata = snapshot_metadata(saved['saved_at'], saved['record_updated_at'], saved['updated_at'],
                                 context_changed=saved['context_changed'], expired=saved['expired'])
    result = saved['result']
    if 'summary' in result:
        from backend.reports import findings
        result['summary'] = findings(result)
    return {**result, '_snapshot': metadata}


def read_photo(complaint_id, image_path, root=None):
    from os import getenv
    root = root or Path(getenv("CP_STORAGE_ROOT", ROOT))
    if not image_path:
        raise HTTPException(404, 'No photograph attached.')
    # Only the exact filename created by Bala's upload endpoint is accepted.
    allowed = {'.jpg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}
    prefix = f'uploads/complaints/{complaint_id}'
    ext = next((ext for ext in allowed if image_path == prefix + ext), None)
    if ext is None:
        raise HTTPException(404, 'Photograph unavailable.')
    folder = (root / 'uploads' / 'complaints').resolve()
    file = folder / (str(complaint_id) + ext)
    try:
        if file.resolve().parent != folder or file.is_symlink():
            raise HTTPException(404, 'Photograph unavailable.')
        with file.open('rb') as stream:
            data = stream.read(5 * 1024 * 1024 + 1)
    except OSError:
        raise HTTPException(404, 'Photograph file unavailable.')
    magic_ok = {'.jpg': data.startswith(b'\xff\xd8\xff'),
                '.png': data.startswith(b'\x89PNG\r\n\x1a\n'),
                '.webp': data.startswith(b'RIFF') and data[8:12] == b'WEBP'}[ext]
    if not magic_ok or len(data) > 5 * 1024 * 1024:
        raise HTTPException(415, 'Invalid or unsupported photograph.')
    return data, allowed[ext]


def current_record(cur, complaint_id, lock=False, *, council):
    cur.execute(f'SELECT updated_at, status, image_path, data_origin FROM public.complaints WHERE complaint_id = %s AND {OFFICER_ANALYSABLE} AND council=%s' + (' FOR SHARE' if lock else ''), (complaint_id, council))
    row = cur.fetchone()
    if not row:
        raise HTTPException(404, 'Complaint not found.')
    return row


@router.post('/complaints/{complaint_id}/analysis')
def save_analysis(complaint_id: UUID, response: Response, current_user: dict = Depends(officer)):
    """Compute using the existing integration, then persist the latest snapshot."""
    from backend.ai_routes import complaint_intelligence
    response.headers.update(NO_CACHE)
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            before = current_record(cur, complaint_id, council=officer_scope(current_user))
        if before['status'] == 'rejected':
            raise HTTPException(409, 'Rejected complaints are not analysed.')
        result = jsonable_encoder(complaint_intelligence(complaint_id, current_user))
        if result.get('status') == 'not_applicable':
            return result
        priority = result.get('smart_priority') or {}
        score = priority.get('score') if priority.get('status') == 'review_required' else None
        level = priority.get('level') if score is not None else None
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 100 or level not in {'low','medium','high','critical'}:
            score = level = None
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            after = current_record(cur, complaint_id, lock=True, council=officer_scope(current_user))
            if before['updated_at'] != after['updated_at'] or before['status'] != after['status']:
                raise HTTPException(409, 'Complaint changed during analysis. Please run again.')
            cur.execute('''INSERT INTO public.complaint_ai_snapshots
                (complaint_id, record_updated_at, saved_at, result, priority_score, priority_level)
                VALUES (%s, %s, CURRENT_TIMESTAMP, %s, %s, %s)
                ON CONFLICT (complaint_id) DO UPDATE SET
                record_updated_at=EXCLUDED.record_updated_at, saved_at=EXCLUDED.saved_at,
                result=EXCLUDED.result, priority_score=EXCLUDED.priority_score,
                priority_level=EXCLUDED.priority_level''',
                (complaint_id, after['updated_at'], Jsonb(result), score, level))
            return saved_snapshot(cur, complaint_id, officer_scope(current_user))
    except psycopg.Error:
        logger.exception('Analysis snapshot storage failed')
        raise HTTPException(503, 'Analysis could not be saved. Check database migration and connection.')


@router.get('/complaints/{complaint_id}/analysis')
def get_saved_analysis(complaint_id: UUID, response: Response, current_user: dict = Depends(officer)):
    response.headers.update(NO_CACHE)
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            return saved_snapshot(cur, complaint_id, officer_scope(current_user))
    except psycopg.Error:
        logger.exception('Snapshot retrieval failed')
        raise HTTPException(503, 'Saved analysis unavailable. Check database setup.')


@router.get('/priority-queue')
def priority_queue(response: Response, current_user: dict = Depends(officer)):
    response.headers.update(NO_CACHE)
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(f'''SELECT s.complaint_id, s.priority_score, s.priority_level, s.saved_at,
                s.record_updated_at FROM public.complaint_ai_snapshots s
                JOIN public.complaints c ON c.complaint_id=s.complaint_id
                WHERE c.data_origin IN ('resident_submission','municipal_record') AND c.council=%s
                AND c.status IN ('submitted','under_review','awaiting_resident_response', 'in_progress')
                AND NOT {STALE} AND s.priority_score IS NOT NULL
                ORDER BY s.priority_score DESC, s.saved_at DESC''', (officer_scope(current_user),))
            return cur.fetchall()
    except psycopg.Error:
        logger.exception('Priority queue retrieval failed')
        raise HTTPException(503, 'Priority queue unavailable. Check database setup.')


@router.get('/complaints/{complaint_id}/photo')
def complaint_photo(complaint_id: UUID, current_user: dict = Depends(officer)):
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            row = current_record(cur, complaint_id, council=officer_scope(current_user))
    except psycopg.Error:
        logger.exception('Complaint photo lookup failed')
        raise HTTPException(503, 'Photograph unavailable.')
    data, media_type = read_photo(complaint_id, row['image_path'])
    return Response(content=data, media_type=media_type, headers=NO_CACHE)


def sanitize_csv_cell(value):
    """Prevent CSV formula injection in spreadsheet applications."""
    if value is None:
        return ''
    text = str(value)
    if text and text[0] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + text
    return text


def _build_filtered_where(region=None, council=None, category=None, status=None, days=None):
    clauses = [LIVE]
    params = []
    if region and region != 'all':
        clauses.append('c.region = %s')
        params.append(region)
    if council and council != 'all':
        clauses.append('c.council = %s')
        params.append(council)
    if category and category != 'all':
        clauses.append('c.category = %s')
        params.append(category)
    if status and status != 'all':
        clauses.append('c.status = %s')
        params.append(status)
    if days is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        clauses.append('c.created_at >= %s')
        params.append(cutoff)
    return ' AND '.join(clauses), params


@router.get('/snapshots')
def snapshot_summaries(response: Response, current_user: dict = Depends(officer)):
    response.headers.update(NO_CACHE)
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(f'''
                SELECT
                    s.complaint_id,
                    s.priority_score,
                    s.priority_level,
                    s.saved_at,
                    s.record_updated_at,
                    c.updated_at AS current_updated_at,
                    (s.record_updated_at <> c.updated_at) AS record_changed,
                    {STALE} AS outdated,
                    COALESCE((s.result->>'review_required')::boolean, TRUE) AS review_required,
                    s.result->'photo_identifier'->>'category' AS photo_category,
                    (s.result->'photo_identifier'->>'accepted')::boolean AS photo_accepted,
                    s.result->'pattern_finder'->>'status' AS pattern_status,
                    s.result->'root_cause'->>'status' AS root_cause_status,
                    s.result->'comeback_detector'->>'recurrence_status' AS comeback_status
                FROM public.complaint_ai_snapshots s
                JOIN public.complaints c ON c.complaint_id = s.complaint_id
                WHERE c.data_origin IN ('resident_submission', 'municipal_record') AND c.council=%s
                AND s.result->>'jurisdiction_scope'=c.council
                ORDER BY s.saved_at DESC
            ''', (officer_scope(current_user),))
            return cur.fetchall()
    except psycopg.Error:
        logger.exception('Snapshot summary retrieval failed')
        raise HTTPException(503, 'Snapshot summaries unavailable.')


@router.get('/analytics')
def officer_analytics(
    response: Response,
    region: str | None = Query(None),
    council: str | None = Query(None),
    category: str | None = Query(None),
    status: str | None = Query(None),
    days: int | None = Query(None, ge=1, le=3650),
    current_user: dict = Depends(officer),
):
    response.headers.update(NO_CACHE)
    where_sql, params = _build_filtered_where(region=region, council=council, category=category, status=status, days=days)
    where_sql += " AND c.council = %s"
    params.append(officer_scope(current_user))
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(f'''
                SELECT
                    c.complaint_id,
                    c.category,
                    c.region,
                    c.council,
                    c.status,
                    c.created_at,
                    c.updated_at,
                    c.resolved_at,
                    s.priority_score,
                    s.priority_level,
                    s.record_updated_at,
                    {STALE} AS outdated,
                    s.result->'comeback_detector'->>'recurrence_status' AS comeback_status
                FROM public.complaints c
                LEFT JOIN public.complaint_ai_snapshots s ON s.complaint_id = c.complaint_id AND s.result->>'jurisdiction_scope'=c.council
                WHERE {where_sql}
                ORDER BY c.created_at ASC
            ''', params)
            rows = cur.fetchall()
    except psycopg.Error:
        logger.exception('Analytics database query failed')
        raise HTTPException(503, 'Analytics data unavailable.')

    by_category = {}
    by_status = {}
    by_region = {}
    by_council = {}
    priority_dist = {'critical': 0, 'high': 0, 'medium': 0, 'low': 0, 'outdated': 0, 'unanalysed': 0}
    recurrence_dist = {}
    daily_counts = {}
    resolution_hours = []

    for r in rows:
        cat = r['category'] or 'unknown'
        st = r['status'] or 'unknown'
        reg = r['region'] or 'unknown'
        cn = r['council'] or 'unassigned'
        by_category[cat] = by_category.get(cat, 0) + 1
        by_status[st] = by_status.get(st, 0) + 1
        by_region[reg] = by_region.get(reg, 0) + 1
        by_council[cn] = by_council.get(cn, 0) + 1

        if r['created_at']:
            day = r['created_at'].astimezone(timezone.utc).date().isoformat()
            daily_counts[day] = daily_counts.get(day, 0) + 1

        if r['record_updated_at'] is None:
            priority_dist['unanalysed'] += 1
        elif r.get('outdated') or r['record_updated_at'] != r['updated_at']:
            priority_dist['outdated'] += 1
        elif r['priority_level'] in ('critical', 'high', 'medium', 'low'):
            priority_dist[r['priority_level']] += 1
        else:
            priority_dist['unanalysed'] += 1

        if r['comeback_status'] and not r.get('outdated'):
            cs = r['comeback_status']
            recurrence_dist[cs] = recurrence_dist.get(cs, 0) + 1

        if st == 'resolved' and r['resolved_at'] is not None and r['created_at'] is not None:
            hrs = (r['resolved_at'] - r['created_at']).total_seconds() / 3600.0
            if hrs >= 0:
                resolution_hours.append(hrs)

    resolved_count = by_status.get('resolved', 0)
    active_count = sum(by_status.get(k, 0) for k in ACTIVE)

    resolution_stats = {
        'eligible_count': len(resolution_hours),
        'avg_hours': round(sum(resolution_hours) / len(resolution_hours), 2) if resolution_hours else None,
        'median_hours': round(statistics.median(resolution_hours), 2) if resolution_hours else None,
        'min_hours': round(min(resolution_hours), 2) if resolution_hours else None,
        'max_hours': round(max(resolution_hours), 2) if resolution_hours else None,
    }

    return {
        'source': 'Penang Operational Database (live records only)',
        'filters': {'region': region, 'council': council, 'category': category, 'status': status, 'days': days},
        'total_complaints': len(rows),
        'active_complaints': active_count,
        'resolved_complaints': resolved_count,
        'unresolved_complaints': len(rows) - resolved_count,
        'by_category': by_category,
        'by_status': by_status,
        'by_region': by_region,
        'by_council': by_council,
        'priority_distribution': priority_dist,
        'recurrence_distribution': recurrence_dist,
        'timeline': [{'date': d, 'count': c} for d, c in sorted(daily_counts.items())],
        'resolution_duration': resolution_stats,
        'generated_at': datetime.now(timezone.utc).isoformat(),
    }


@router.get('/nyc-reference')
def nyc_reference_statistics(response: Response, current_user: dict = Depends(officer)):
    response.headers.update(NO_CACHE)
    nyc_path = ROOT / 'docs' / 'nyc_statistics.json'
    priority_path = ROOT / 'docs' / 'priority_evidence.json'
    if not nyc_path.exists() and not priority_path.exists():
        raise HTTPException(404, 'NYC reference statistics files not found.')
    nyc_data = json.loads(nyc_path.read_text(encoding='utf-8')) if nyc_path.exists() else None
    priority_data = json.loads(priority_path.read_text(encoding='utf-8')) if priority_path.exists() else None
    return {
        'label': 'External Historical Reference — NYC 311',
        'nyc_statistics': nyc_data,
        'priority_evidence': priority_data,
    }


@router.get('/export.csv')
def export_complaints_csv(
    region: str | None = Query(None),
    council: str | None = Query(None),
    category: str | None = Query(None),
    status: str | None = Query(None),
    days: int | None = Query(None, ge=1, le=3650),
    current_user: dict = Depends(officer),
):
    where_sql, params = _build_filtered_where(region=region, council=council, category=category, status=status, days=days)
    where_sql += " AND c.council = %s"
    params.append(officer_scope(current_user))
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(f'''
                SELECT
                    c.complaint_id,
                    c.title,
                    c.description,
                    c.category,
                    c.status,
                    c.region,
                    c.council,
                    c.address,
                    c.latitude,
                    c.longitude,
                    c.data_origin,
                    c.created_at,
                    c.updated_at,
                    c.resolved_at,
                    s.priority_score,
                    s.priority_level,
                    s.saved_at AS analysis_saved_at,
                    (s.record_updated_at IS NOT NULL AND {STALE}) AS analysis_outdated
                FROM public.complaints c
                LEFT JOIN public.complaint_ai_snapshots s ON s.complaint_id = c.complaint_id AND s.result->>'jurisdiction_scope'=c.council
                WHERE {where_sql}
                ORDER BY c.created_at DESC
            ''', params)
            rows = cur.fetchall()
    except psycopg.Error:
        logger.exception('CSV export query failed')
        raise HTTPException(503, 'Unable to export complaint records.')

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        'complaint_id', 'title', 'description', 'category', 'status',
        'region', 'council', 'address', 'latitude', 'longitude',
        'data_origin', 'created_at', 'updated_at', 'resolved_at',
        'saved_priority_score', 'saved_priority_level', 'analysis_saved_at', 'analysis_outdated',
    ])
    for r in rows:
        writer.writerow([
            sanitize_csv_cell(r['complaint_id']),
            sanitize_csv_cell(r['title']),
            sanitize_csv_cell(r['description']),
            sanitize_csv_cell(r['category']),
            sanitize_csv_cell(r['status']),
            sanitize_csv_cell(r['region']),
            sanitize_csv_cell(r['council']),
            sanitize_csv_cell(r['address']),
            r['latitude'] if r['latitude'] is not None else '',
            r['longitude'] if r['longitude'] is not None else '',
            sanitize_csv_cell(r['data_origin']),
            r['created_at'].isoformat() if r['created_at'] else '',
            r['updated_at'].isoformat() if r['updated_at'] else '',
            r['resolved_at'].isoformat() if r['resolved_at'] else '',
            r['priority_score'] if r['priority_score'] is not None else '',
            sanitize_csv_cell(r['priority_level']),
            r['analysis_saved_at'].isoformat() if r['analysis_saved_at'] else '',
            bool(r['analysis_outdated']) if r['analysis_saved_at'] else '',
        ])

    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')
    headers = {
        **NO_CACHE,
        'Content-Disposition': f'attachment; filename="civicpulse-complaints-{stamp}.csv"',
    }
    return Response(content=buf.getvalue(), media_type='text/csv; charset=utf-8', headers=headers)
