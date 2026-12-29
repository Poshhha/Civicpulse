import pytest
from backend.routing import recommend_department, resolve_region, valid_capture_recipient


@pytest.mark.parametrize('category,expected',[
    ('blocked_drain','drainage'),('flooding','engineering'),('pothole','roads'),
    ('illegal_dumping','waste'),('streetlight_out','lighting'),('bad_odour','environment'),
    (None,None),('unknown',None),
])
def test_department_recommendation(category,expected):
    assert recommend_department(category)==expected


def test_location_cues_fail_closed():
    assert resolve_region(5.4,100.31,None)==('island','MBPP')
    assert resolve_region(5.4,100.45,None)==('mainland','MBSP')
    assert resolve_region(5.4,100.36,'island')==(None,None)
    assert resolve_region(5.4,100.31,'mainland')==(None,None)
    assert resolve_region(3,101,None)==(None,None)
    assert resolve_region(None,None,None)==(None,None)


@pytest.mark.parametrize('value,expected',[
    ('mbpp.roads@capture.invalid',True),
    ('somebody@gmail.com',False),('staff@mbpp.gov.my',False),
    ('mbpp@capture.invalid.evil',False),('bad\n@capture.invalid',False),
])
def test_prototype_recipients(value,expected):
    assert valid_capture_recipient(value)==expected
