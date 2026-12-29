"""Private investigation notes and role-scoped complaint history."""

import logging
from uuid import UUID, uuid4

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Response
from psycopg.rows import dict_row
from pydantic import BaseModel

from backend.auth import require_role
from backend.governance import officer_scope
from backend.database import get_connection


router = APIRouter(prefix='/api/complaints', tags=['Complaint activity'])
officer = require_role('officer')
complaint_reader = require_role('resident', 'officer')
logger = logging.getLogger(__name__)
MAX_NOTE_LENGTH = 4000
NO_STORE = {'Cache-Control': 'no-store'}


class NoteCreate(BaseModel):
    note_text: str


def database_error(error):
    logger.warning('Complaint activity database operation failed (SQLSTATE %s).', error.sqlstate)
    return HTTPException(503, 'Complaint activity is temporarily unavailable.', headers=NO_STORE)


@router.get('/{complaint_id}/notes')
def list_notes(complaint_id: UUID, response: Response, current_user: dict = Depends(officer)):
    response.headers.update(NO_STORE)
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT n.note_id, n.note_text, n.created_at, u.full_name AS officer_name
                FROM public.complaints c
                LEFT JOIN public.complaint_notes n ON n.complaint_id = c.complaint_id
                LEFT JOIN public.users u ON u.user_id = n.officer_id
                WHERE c.complaint_id = %s AND c.council = %s AND c.data_origin IN ('resident_submission','municipal_record','synthetic')
                ORDER BY n.created_at, n.note_id
            ''', (complaint_id, officer_scope(current_user)))
            rows = cur.fetchall()
    except psycopg.Error as error:
        raise database_error(error) from error

    if not rows:
        raise HTTPException(404, 'Complaint not found.', headers=NO_STORE)
    return [row for row in rows if row['note_id'] is not None]


@router.post('/{complaint_id}/notes', status_code=201)
def add_note(complaint_id: UUID, body: NoteCreate, response: Response, current_user: dict = Depends(officer)):
    response.headers.update(NO_STORE)
    note_text = body.note_text.strip()
    if not 1 <= len(note_text) <= MAX_NOTE_LENGTH or '\x00' in note_text:
        raise HTTPException(422, 'Enter an investigation note between 1 and 4000 characters.', headers=NO_STORE)

    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                INSERT INTO public.complaint_notes (note_id, complaint_id, officer_id, note_text)
                SELECT %s, c.complaint_id, %s, %s
                FROM public.complaints c WHERE c.complaint_id = %s AND c.council = %s AND c.data_origin IN ('resident_submission','municipal_record','synthetic')
                RETURNING note_id, note_text, created_at
            ''', (uuid4(), current_user['user_id'], note_text, complaint_id, officer_scope(current_user)))
            note = cur.fetchone()
    except psycopg.Error as error:
        raise database_error(error) from error

    if note is None:
        raise HTTPException(404, 'Complaint not found.', headers=NO_STORE)
    return {**note, 'officer_name': current_user['full_name']}


@router.get('/{complaint_id}/status-history')
def list_status_history(complaint_id: UUID, response: Response, current_user: dict = Depends(complaint_reader)):
    response.headers.update(NO_STORE)
    is_officer = current_user['role'] == 'officer'
    try:
        with get_connection() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute('''
                SELECT h.history_id, h.previous_status, h.new_status, h.changed_at,
                       u.full_name AS officer_name
                FROM public.complaints c
                LEFT JOIN public.complaint_status_history h ON h.complaint_id = c.complaint_id
                LEFT JOIN public.users u ON %s AND u.user_id = h.changed_by
                WHERE c.complaint_id = %s AND ((%s AND c.council = %s AND c.data_origin IN ('resident_submission','municipal_record','synthetic')) OR (NOT %s AND c.data_origin IN ('resident_submission','municipal_record') AND c.user_id = %s))
                ORDER BY h.changed_at, h.history_id
            ''', (is_officer, complaint_id, is_officer, officer_scope(current_user) if is_officer else None, is_officer, current_user['user_id']))
            rows = cur.fetchall()
    except psycopg.Error as error:
        raise database_error(error) from error

    if not rows:
        raise HTTPException(404, 'Complaint not found.', headers=NO_STORE)
    history = [row for row in rows if row['history_id'] is not None]
    if not is_officer:
        for entry in history:
            entry.pop('officer_name')
    return history
