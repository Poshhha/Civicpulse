from fastapi import HTTPException
import pytest

from backend.governance import effective_user, officer_scope


def test_scope_normalization():
    user = {'role':'officer','government_scope':'STATE'}
    assert effective_user(user)['role'] == 'state_admin'
    assert user['role'] == 'officer'
    for council in ('MBPP','MBSP'):
        u = effective_user({'role':'officer','government_scope':council})
        assert officer_scope(u)==council


@pytest.mark.parametrize('user',[
    {'role':'officer'}, {'role':'officer','government_scope':'STATE'},
    {'role':'resident','government_scope':'MBPP'},
    {'role':'state_admin','government_scope':'MBSP'},
    {'role':'officer','government_scope':'unknown'},
])
def test_scope_fails_closed(user):
    with pytest.raises(HTTPException) as exc:
        officer_scope(user)
    assert exc.value.status_code==403
