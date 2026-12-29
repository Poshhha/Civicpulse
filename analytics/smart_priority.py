"""Explainable officer triage support, not a trained urgency classifier."""
import json,re,math
from datetime import datetime,timezone
from functools import lru_cache
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BASE={'blocked_drain':20,'flooding':30,'pothole':25,'illegal_dumping':15,'streetlight_out':20,'bad_odour':15}
ACTIVE={'submitted','under_review','in_progress'}
LIVE={'resident_submission','municipal_record'}
SYNTHETIC={'synthetic'}
# Explicit reported signs only. Never use inferred root causes as verified danger.
CRITICAL={ 'People reportedly trapped':r'\b(?:people|person|child|children|residents?|someone|motorists?)\s+(?:are\s+|is\s+|were\s+|remain\s+)?trapped\b', 'Exposed electrical hazard':r'\b(?:exposed live wires?|live electrical wires?|sparking wires?|electrical sparks?)\b', 'Reported injury':r'\b(?:someone|person|child|pedestrian|motorcyclist|driver|people)\s+(?:was\s+|is\s+|were\s+|are\s+|has been\s+)?(?:injured|electrocuted)\b', 'Rapidly rising water':r'\b(?:rapidly rising water|water (?:is )?rising rapidly)\b'}
HIGH={'Road access reportedly blocked':r'\b(?:road (?:is )?(?:completely )?blocked|blocked (?:the )?(?:entire road|traffic lane|emergency access)|impassable road)\b','Dangerous roadway condition':r'\b(?:deep pothole|large pothole|pothole on (?:a |the )?highway|pothole - highway|open manhole|collapsed drain cover)\b','Water entering buildings':r'\b(?:water (?:is )?entering|flooding inside) (?:homes?|houses?|buildings?|shops?)\b','Suspected hazardous substance':r'\b(?:chemical spill|chemical fumes|toxic fumes|gas leak|sewage overflowing)\b'}
IMPACT={'Multiple streetlights affected':r'\b(?:multiple street lights out|multiple streetlights|several street lights|several streetlights)\b','Sensitive public location mentioned':r'\b(?:school entrance|hospital entrance|pedestrian crossing|bus stop|school zone)\b','Multiple households affected':r'\b(?:several houses|multiple households|many residents)\b'}
# Malay safety rules v1
CRITICAL.update({
    'Reported trapped people (Malay)': r'\b(?:orang|mangsa|penduduk|kanak-kanak|pemandu)\s+(?:masih\s+)?terperangkap\b',
    'Reported electrical danger (Malay)': r'\b(?:wayar elektrik terdedah|wayar hidup terdedah|percikan api elektrik|wayar mengeluarkan percikan api)\b',
    'Reported injury (Malay)': r'\b(?:orang|mangsa|penduduk|pemandu|penunggang)\s+(?:telah\s+)?(?:cedera|terkena renjatan elektrik)\b',
    'Reported dangerous flooding (Malay)': r'\b(?:banjir mengancam nyawa|air naik dengan cepat|air naik mendadak)\b',
})
HIGH.update({
    'Reported dangerous road (Malay)': r'\b(?:jalan runtuh|jalan terputus|jalan tidak boleh dilalui|lubang jalan yang dalam|penutup longkang runtuh)\b',
    'Reported water entering buildings (Malay)': r'\bair (?:telah )?masuk ke (?:dalam )?(?:rumah|kedai|bangunan)\b',
    'Reported hazardous substance (Malay)': r'\b(?:kebocoran gas|tumpahan bahan kimia|asap toksik)\b',
})
IMPACT.update({'Sensitive public location (Malay)': r'\b(?:pintu masuk sekolah|pintu masuk hospital|lintasan pejalan kaki|hentian bas)\b'})

# Informal bilingual phrases. These only trigger the existing signal weights.
CRITICAL.update({
    'Reported entrapment': r'\b(?:kids?|budak|anak|orang|penduduk|residents?|people)\s+(?:are |is |masih |dah )?(?:stuck in (?:the )?flood|trapped|terperangkap)\b',
    'Reported electrical sparks': r'\b(?:wayar|wires?|cables?|kabel) (?:elektrik |is |are )?(?:sparking|berpercik|keluar percikan api)\b',
    'Reported fast rising water': r'\b(?:air|water) (?:dah |is |sedang )?(?:naik (?:sangat )?(?:cepat|laju)|rising (?:very )?fast)\b',
})
HIGH.update({
    'Road reportedly impassable': r"\b(?:jalan|road) (?:dah |is )?(?:tak (?:boleh|leh) (?:lalu|dilalui)|tertutup|blocked|cannot pass|can['\u2019]t pass)\b",
    'Reported deep road hole': r'\b(?:lubang (?:jalan )?(?:besar|dalam)|pothole (?:besar|dalam)|jalan berlubang teruk|big pothole)\b',
    'Reported indoor flooding': r'\b(?:air|water) (?:dah |sudah )?masuk (?:dalam )?(?:rumah|kedai|bangunan)\b',
})
IMPACT.update({
    'Reported public exposure': r'\b(?:depan (?:sekolah|hospital)|perhentian bas|bus station|outside (?:a |the )?(?:school|hospital)|ramai penduduk|banyak rumah|many homes)\b',
})

@lru_cache(maxsize=1)
def evidence():
    return json.loads((ROOT/'docs/priority_evidence.json').read_text(encoding='utf-8'))
def time(v):
    t=v if isinstance(v,datetime) else datetime.fromisoformat(str(v).replace('Z','+00:00'))
    if t.tzinfo is None: raise ValueError('timezone required')
    return t.astimezone(timezone.utc)
def signals(text,rules):
    found=[]
    for label,pattern in rules.items():
        for m in re.finditer(pattern,text,re.I):
            prefix=re.split(r'[.!?;\n]|\b(?:but|tetapi|namun|tapi)\b',text[:m.start()],flags=re.I)[-1]
            suffix=text[m.end():m.end()+45]
            if re.search(r'\b(?:no|not|never|without|false alarm|denied|was not|is not|tiada|tidak|bukan|tanpa|belum|tak|takde|tak ada|x|if|kalau|jika)\b', ' '.join(prefix.split()[-8:]),re.I) or re.match(r'\s+(?:is|are|was|were)?\s*(?:not|no longer|tidak lagi|sudah tiada)\b',suffix,re.I): continue
            found.append(label); break
    return found

def assess_priority(row, *, pattern=None, comeback=None, as_of=None, benchmarks=None):
    origin = row.get('data_origin')
    is_synthetic = origin in SYNTHETIC
    if origin not in (LIVE | SYNTHETIC) or row.get('status') not in ACTIVE:
        return {'status':'not_applicable','reason':'Only active live or synthetic demo complaints are prioritised.','review_required':True}
    cat=row.get('category')
    if cat not in BASE: return {'status':'insufficient_evidence','reason':'Unsupported or missing category.','review_required':True}
    text = ' '.join(str(row.get('description') or '').split())
    reported = str(row.get('title') or '') + '. ' + text
    critical=signals(reported,CRITICAL); high=signals(reported,HIGH); impact=signals(reported,IMPACT)
    notes=[]; factors={'category_baseline':BASE[cat],'reported_safety':40 if critical else 30 if high else 0,'public_impact':15 if impact else 0,'waiting':0,'related_reports':0,'possible_recurrence':0}
    now=time(as_of) if as_of is not None else datetime.now(timezone.utc)
    age=None; benchmark=None
    try:
        age=(now-time(row.get('created_at'))).total_seconds()/3600
        if not math.isfinite(age) or age<0: raise ValueError('future report')
        benchmark=(benchmarks if benchmarks is not None else evidence())['categories'][cat]
        p50,p90=benchmark['p50_hours'],benchmark['p90_hours']
        if age>=p90: factors['waiting']=25
        elif age>=p50: factors['waiting']=15
        else: factors['waiting']=round(15*age/max(p50,.001),2)
    except (ValueError,TypeError,KeyError,OSError):
        if age is not None and age<0: age=None
        notes.append('Waiting benchmark unavailable; manual review needed.')
    p=pattern or {}; c=comeback or {}
    if p.get('status')=='potential_relationships_found':
        ids={str(m['complaint']['complaint_id']) for m in p.get('related_complaints',[]) if isinstance(m,dict) and isinstance(m.get('complaint'),dict) and m['complaint'].get('complaint_id') is not None and m['complaint'].get('data_origin')==row.get('data_origin') and str(m['complaint']['complaint_id'])!=str(row.get('complaint_id'))}
        factors['related_reports']=min(len(ids)*3,10)
    if c.get('recurrence_status')=='potential_recurrence': factors['possible_recurrence']=10
    if p.get('status') in (None,'insufficient_evidence','unavailable','model_unavailable') or c.get('recurrence_status') in (None,'insufficient_evidence','unavailable'):
        notes.append('Related or historical evidence incomplete; zero contribution is not proof of absence.')
    if not text: notes.append('Description missing; safety evidence incomplete.')
    if row.get('latitude') is None or row.get('longitude') is None: notes.append('Location missing; spatial context incomplete.')
    score=min(100,round(sum(factors.values()),2)); score=max(score,85 if critical else 65 if high else 0)
    level='critical' if critical else 'high' if high or score>=65 else 'medium' if score>=35 else 'low'
    # Administrative waiting and report volume alone must never create a critical emergency.
    if not critical: score=min(score,84)
    factors['triage_adjustment']=round(score-sum(factors.values()),2)
    advice={'critical':'Escalate immediately for human safety assessment; contact appropriate emergency responders if danger is imminent.','high':'Prompt officer review and site assessment.','medium':'Schedule officer assessment and review backlog.','low':'Routine review; verify whether unreported safety risks are present.'}[level]
    extra_notes = ['DEMO / SYNTHETIC priority score: isolated from live operational queues, SLAs, analytics, and council dispatch.'] if is_synthetic else []
    if is_synthetic:
        advice = f'[DEMO ONLY] {advice}'
    return {'status':'review_required','score':score,'level':level,'data_origin':origin,'is_synthetic':is_synthetic,'priority_scope':'synthetic_demo' if is_synthetic else 'operational_live','score_components':factors,'reported_safety_signals':critical+high,'reported_impact_signals':impact,'waiting_hours':round(age,2) if age is not None and math.isfinite(age) else None,'benchmark':{k:benchmark[k] for k in ('n','p50_hours','p90_hours')} if benchmark else None,'recommendation':advice,'review_required':True,'as_of':now.isoformat(),'limitations':extra_notes+notes+['Reported signs are not verified facts; English and Malay phrase rules can miss hazards or misread context.','NYC closure benchmarks are a provisional backlog proxy, not Penang SLA or urgency labels.','Scores and thresholds are project heuristics, not probabilities or official emergency classifications.','No automatic complaint status, category or dispatch change.']}
