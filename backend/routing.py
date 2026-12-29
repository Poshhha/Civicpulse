"""Conservative prototype routing. No official boundary or directory claims."""
import re

CATEGORY_DEPARTMENT = {
    'blocked_drain': 'drainage', 'flooding': 'engineering',
    'pothole': 'roads', 'illegal_dumping': 'waste',
    'streetlight_out': 'lighting', 'bad_odour': 'environment',
}


def recommend_department(category):
    return CATEGORY_DEPARTMENT.get(category)


def suggest_region(latitude, longitude):
    if latitude is None or longitude is None:
        return None
    # Existing CivicPulse interior coordinate cues, not official polygons.
    if 5.27 <= latitude <= 5.47 and 100.21 <= longitude <= 100.335:
        return 'island'
    if 5.17 <= latitude <= 5.53 and 100.39 <= longitude <= 100.49:
        return 'mainland'
    return None


def resolve_region(latitude, longitude, reported_region):
    # Ambiguous or conflicting reports go to state review, never trust an
    # unchecked client selection for authorization scope.
    suggested = suggest_region(latitude, longitude)
    if reported_region and reported_region != suggested:
        return None, None
    return suggested, {'island': 'MBPP', 'mainland': 'MBSP'}.get(suggested)


def valid_capture_recipient(value):
    return bool(re.fullmatch(r'[a-z0-9._+-]+@capture[.]invalid', value or ''))
