"""Render the same reviewed facts in the portal, PDF and council email."""
from io import BytesIO
from backend.mail_utils import maps_link
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, KeepTogether


def findings(result):
    priority = result.get('smart_priority', {})
    pattern = result.get('pattern_finder', {})
    comeback = result.get('comeback_detector', {})
    root = result.get('root_cause', {})
    hypotheses = root.get('hypotheses', [])
    top = hypotheses[0] if hypotheses else {}
    radar = result.get('risk_radar', {})
    def lines(value):
        return [value] if isinstance(value, str) else value or []
    return {
        'priority': priority.get('level'),
        'related': (len(pattern.get('related_complaints', [])) if pattern.get('status') in
                    ('potential_relationships_found', 'no_related_complaints', 'no_eligible_candidates') else None),
        'recurrence': comeback.get('recurrence_status', 'unavailable'),
        'previous': [c['representative_complaint_id'] for c in comeback.get('previous_incident_candidates', [])
                     if c.get('decision') == 'potential_recurrence'],
        'hypotheses': [h['root_cause'] for h in hypotheses[:2]],
        'inspect': lines(top.get('recommended_investigation') or comeback.get('recommended_investigation')),
        'actions': lines(top.get('recommended_actions')),
        'missing': top.get('missing_evidence', {}).get('inspection_not_verified', [])[:3],
        'hotspot': radar.get('hotspot'),
        'radar_status': radar.get('status', 'unavailable'),
    }


def sections(row, result):
    f = findings(result)
    hotspot = f['hotspot']
    location = row.get('address') or 'Address unavailable'
    if row['latitude'] is not None:
        location += f" ({row['latitude']}, {row['longitude']})"
    link = maps_link(row.get('latitude'), row.get('longitude'))
    mode = (row.get('reporting_mode') or 'normal').lower()
    privacy_note = (
        'Reporter identity withheld (anonymous guest report).' if mode == 'anonymous' or row.get('is_anonymous')
        else 'Reporter identity withheld (identity-protected report).' if mode == 'identity_protected'
        else ''
    )
    return [
        ('Complaint', [str(row['complaint_id']), row['title'], row['description'] or 'Photograph only', location, link, privacy_note]),
        ('Review', [
            f"Category: {row['category'] or 'Unknown'} ({row['category_state']})",
            f"AI suggestion: {result.get('photo_identifier', {}).get('category') or 'Review needed'}",
            f"Council: {row['council'] or 'Unassigned'} ({'confirmed' if row['council_confirmed'] else 'verify jurisdiction'})",
            f"Prototype department: {row.get('department_code') or 'Not assigned'}",
            f"Saved priority: {f['priority'] or 'Review needed'}",
            f"Analysis saved: {result['_snapshot']['saved_at']}",
            'Outdated analysis. Reanalyse before acting.' if result['_snapshot']['outdated'] else '',
        ]),
        ('Context', [
            f"Related reports: {f['related'] if f['related'] is not None else 'Insufficient evidence'}",
            f"Recurrence: {f['recurrence']}", *f['previous'],
            f"Hotspot: {hotspot['report_count']} reports, {hotspot['active_count']} active" if hotspot else
            f"Radar: {f['radar_status']}",
        ]),
        ('Possible causes - unverified', f['hypotheses'] or ['Insufficient evidence to rank causes.']),
        ('Field investigation', f['inspect'] or ['Inspect the reported location and verify responsibility.']),
        ('Possible actions after verification', f['actions'] or ['Determine appropriate work after inspection.']),
        ('Check on site', f['missing'] + ['AI cues and reported risks require independent verification.']),
    ]


def render_pdf(row, result, photo=None):
    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=A4, topMargin=75, bottomMargin=54,
                            leftMargin=46, rightMargin=46, title='CivicPulse | Investigation')
    def page(canvas, document):
        canvas.setFillColor(colors.HexColor('#102638'))
        canvas.rect(0, A4[1]-57, A4[0], 57, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont('Helvetica-Bold', 16)
        canvas.drawString(46, A4[1]-36, 'CivicPulse AI   /   Investigation report')
        canvas.setFont('Helvetica', 10)
        canvas.setFillColor(colors.HexColor('#087A84'))
        canvas.drawString(46, 25, 'Academic prototype  |  Officer review required  |  Confidential')
        canvas.drawRightString(A4[0]-46, 25, f'Page {document.page}')
    heading = ParagraphStyle('heading', fontName='Helvetica-Bold', fontSize=13, leading=18,
                             textColor=colors.HexColor('#087A84'), spaceBefore=10, keepWithNext=True)
    body = ParagraphStyle('body', fontName='Helvetica', fontSize=11, leading=15, spaceAfter=4)
    parts = []
    if row['is_demo']:
        parts.append(Paragraph('FICTIONAL DEMO - do not forward', heading))
    for label, lines in sections(row, result):
        parts.append(Paragraph(label, heading))
        for line in lines:
            if line:
                parts.append(Paragraph(escape(str(line).replace('_', ' ')), body))
    if photo:
        image = Image(BytesIO(photo))
        image._restrictSize(460, 265)
        parts.append(KeepTogether([Spacer(1, 10), Paragraph('Submitted photograph', heading), image]))
    doc.build(parts, onFirstPage=page, onLaterPages=page)
    return stream.getvalue()
