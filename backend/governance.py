"""Phase 4 jurisdiction policy. Scope is read from the database on each request."""
from fastapi import HTTPException

COUNCILS = ('MBPP', 'MBSP')


def effective_user(user):
    user = dict(user)
    if user.get('role') == 'officer' and user.get('government_scope') == 'STATE':
        user['role'] = 'state_admin'
    return user


def officer_scope(user):
    if user.get('role') != 'officer' or user.get('government_scope') not in COUNCILS:
        raise HTTPException(403, 'A council officer assignment is required.')
    return user['government_scope']
