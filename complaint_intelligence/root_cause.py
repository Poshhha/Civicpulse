"""Evidence-based hypothesis ranking. No confirmed diagnosis or probability claims."""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime, timezone
from functools import lru_cache
import json
from math import asin, cos, radians, sin, sqrt, isfinite
from pathlib import Path
import re
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
KB_PATH = ROOT / 'datasets/knowledge/root_cause_knowledge.json'
CATEGORIES = {'blocked_drain','flooding','pothole','illegal_dumping','streetlight_out','bad_odour'}
WEIGHTS = {'category': 0.15, 'visual': 0.30, 'text': 0.35, 'related': 0.10, 'history': 0.10}
# Starting heuristics; tune only on held-out development data.
MIN_SIGNAL = 0.32
NEGATION = re.compile(r"\b(?:no|not|never|without|neither|nor|isn't|aren't|wasn't|weren't|don't|doesn't|didn't|tiada|tidak|tak|bukan|tanpa|belum)\b", re.I)

def load_knowledge(path=KB_PATH):
    rows = json.loads(Path(path).read_text(encoding='utf-8'))
    expected = {'blocked_drain':8,'flooding':10,'pothole':8,'illegal_dumping':8,'streetlight_out':8,'bad_odour':8}
    required = {'scenario_id','category','root_cause','description','symptoms','visual_indicators','text_indicators','related_categories','supporting_evidence','contradicting_evidence','consequences','severity_indicators','recommended_investigation','recommended_actions','responsible_department','references'}
    if Counter(x['category'] for x in rows) != expected or len({x['scenario_id'] for x in rows}) != 50 or any(not required <= x.keys() or not x['references'] for x in rows):
        raise ValueError('Unexpected root-cause knowledge schema or scenario counts')
    return rows

def unit(x):
    if isinstance(x, bool) or not isinstance(x,(int,float)) or not isfinite(x) or not 0 <= x <= 1:
        raise ValueError('Score must be a finite number in [0,1]')
    return float(x)

def tokens(text):
    return set(re.findall(r'[a-z0-9]+',text.lower()))

def clauses(text):
    return [s.strip() for s in re.split(r'[.!?;\n]+|\b(?:but|however|tetapi|tapi|namun)\b',text,flags=re.I) if s.strip()]

def lexical(a,b):
    # Baseline only: overlap coefficient penalises irrelevant terms less than Jaccard.
    x,y=tokens(a),tokens(b)
    return len(x&y)/max(1,sqrt(len(x)*len(y)))

class LexicalSimilarity:
    name='lexical_baseline'
    def scores(self, query, passages):
        return [lexical(query,p) for p in passages]

class SemanticSimilarity:
    name='sentence-transformers/all-MiniLM-L6-v2'
    def __init__(self):
        from sentence_transformers import SentenceTransformer
        self.model=SentenceTransformer(self.name,device='cpu')
    @lru_cache(maxsize=2)
    def _encode_passages(self, texts):
        return self.model.encode(list(texts),normalize_embeddings=True,show_progress_bar=False)
    @lru_cache(maxsize=128)
    def _encode_query(self, query):
        return self.model.encode([query],normalize_embeddings=True,show_progress_bar=False)[0]
    def scores(self,query,passages):
        if not passages: return []
        q=self._encode_query(query)
        matrix=self._encode_passages(tuple(passages))
        return [max(0.,min(1.,float(x))) for x in matrix @ q]

def _time(x):
    d=datetime.fromisoformat(x.replace('Z','+00:00'))
    if d.tzinfo is None: raise ValueError('Use timezone-aware ISO timestamps')
    return d.astimezone(timezone.utc)

def _location(c):
    lat,lon=c.get('latitude'),c.get('longitude')
    if lat is None or lon is None: return None
    if not (isinstance(lat,(int,float)) and isinstance(lon,(int,float)) and -90<=lat<=90 and -180<=lon<=180): raise ValueError('Invalid coordinates')
    return lat,lon

def _distance(a,b):
    # Same haversine formula as the starter geographic utility; standalone for tests.
    x,y=map(radians,a); u,v=map(radians,b)
    h=sin((u-x)/2)**2+cos(x)*cos(u)*sin((v-y)/2)**2
    return 2*6371000*asin(sqrt(min(1,max(0,h))))

def context_records(current, records, history=False):
    """Filter prior records; no location/time means no spatial corroboration."""
    origin=_location(current); timestamp=current.get('created_at'); seen=set(); out=[]
    if origin is None or not timestamp: return out
    now=_time(timestamp)
    for r in records or []:
        if r.get('status') == 'rejected': continue
        rid=r.get('complaint_id')
        if not rid or rid==current.get('complaint_id') or rid in seen: continue
        if r.get('data_origin') not in ('synthetic','resident_submission','municipal_record'): continue
        # Never mix synthetic and real reports, or use NYC coordinates as local evidence.
        if (current.get('data_origin')=='synthetic') != (r.get('data_origin')=='synthetic'): continue
        loc=_location(r)
        if loc is None or not r.get('created_at'): continue
        days=(now-_time(r['created_at'])).total_seconds()/86400
        distance=_distance(origin,loc)
        if days<0 or days>(365 if history else 7) or distance>(50 if history else 250): continue
        if history and days<=7: continue
        if r.get('category') not in CATEGORIES: continue
        seen.add(rid); out.append((r, distance, days))
    return out

def rank_hypotheses(complaints: dict, knowledge_base=None, *, similarity=None, nearby_complaints=None, history=None):
    """Rank one complaint dict. Extra context lists are optional. Never mutate inputs."""
    if not isinstance(complaints,dict): raise TypeError('Expected one root-cause input object')
    current=complaints
    kb=load_knowledge() if knowledge_base is None else knowledge_base
    sim=similarity if similarity is not None else LexicalSimilarity()
    desc=current.get('description') or ''
    if not isinstance(desc,str): raise ValueError('description must be string or null')
    positive=[p for p in clauses(desc) if not NEGATION.search(p)]
    negated=[p for p in clauses(desc) if NEGATION.search(p)]
    image=current.get('image_analysis') or {}
    predictions={}
    for p in image.get('category_predictions',[]):
        if p['category'] not in CATEGORIES: raise ValueError('Unknown category')
        predictions[p['category']]=max(predictions.get(p['category'],0),unit(p['score']))
    # Resident/starter category is an unverified fallback, not an image prediction.
    fallback=current.get('category')
    if fallback is not None and fallback not in CATEGORIES: raise ValueError('Unknown category')
    if not predictions and fallback: predictions[fallback]=0.55
    vocabulary={v for s in kb for v in s['visual_indicators']}
    present={}; absent={}; uncertain=[]; warnings=[]
    if negated: warnings.append('Negated description clauses excluded from automatic matching; review manually: '+ ' | '.join(negated))
    for o in image.get('observations',[]):
        label=o['label']; score=unit(o['score']); state=o['state']; source=o.get('source','unknown')
        if label not in vocabulary: warnings.append('Ignored unknown observation: '+label); continue
        if state not in ('present','absent','uncertain'): raise ValueError('Unknown observation state')
        # Model non-detection does not establish absence. Only explicit human review can.
        if state=='present' and score>=0.55:
            present[label]=max(present.get(label,0),score)
        elif state=='absent' and source=='human_review' and score>=0.8:
            absent[label]=max(absent.get(label,0),score)
        else: uncertain.append(label)
    conflicts=set(present)&set(absent)
    for label in conflicts:
        del present[label]; del absent[label]; warnings.append('Conflicting observations ignored: '+label)
    verified=current.get('verified_observations') or []
    # Only trusted officer/backend data may populate verified_observations in production.
    if not all(isinstance(x,str) for x in verified): raise ValueError('verified_observations must contain strings')
    verified={x.strip().casefold() for x in verified}
    nearby=context_records(current,nearby_complaints if nearby_complaints is not None else current.get('nearby_complaints'))
    past=context_records(current,history if history is not None else current.get('history'),history=True)
    # Retrieve both specific cues and a coherent scenario profile. The lexical
    # baseline keeps its original cue set for reproducible baseline comparisons.
    # Do not match recommended actions, consequences or contradictory evidence:
    # these are not observations that establish a possible cause.
    corpus = []
    offsets = []
    for s in kb:
        passages = list(s['text_indicators'])
        if sim.name != 'lexical_baseline':
            passages.extend([
                s['root_cause'],
                s['description'],
                *s['symptoms'],
                *s['supporting_evidence'],
                ' '.join([
                    s['root_cause'] + '.',
                    s['description'],
                    'Symptoms: ' + '; '.join(s['symptoms']) + '.',
                    'Reported indicators: ' + '; '.join(s['text_indicators']) + '.',
                ]),
            ])
        # Preserve order and avoid redundant comparisons within a scenario.
        passages = list(dict.fromkeys(p.strip() for p in passages if p.strip()))
        start = len(corpus)
        corpus.extend(passages)
        offsets.append((start, len(corpus)))
    sims=[(p,sim.scores(p,corpus)) for p in positive]
    results=[]
    for s,(start,end) in zip(kb,offsets):
        cat=s['category']; key=s['scenario_id']
        matched=[(v,present[v]) for v in s['visual_indicators'] if v in present]
        missing=[v for v in s['visual_indicators'] if v not in present and v not in absent]
        opposed=[v for v in s['visual_indicators'] if v in absent]
        # Reward distinctive observations more than common water/waste indicators.
        def rarity(v): return 1/sqrt(sum(v in z['visual_indicators'] for z in kb))
        visual=min(1.,sum(score*rarity(v) for v,score in matched)/0.85)
        best=(0.,'', '')
        for p,arr in sims:
            for i in range(start,end):
                if arr[i]>best[0]: best=(arr[i],p,corpus[i])
        raw_text=best[0]
        text=max(0., (raw_text-0.25)/0.75) if sim.name!='lexical_baseline' else raw_text
        supporting=[x for x in s['supporting_evidence'] if x.casefold() in verified]
        contradicting=[x for x in s['contradicting_evidence'] if x.casefold() in verified]
        # Use related-category reports only as weak context, not proof of connection.
        related=[]
        for r,d,days in nearby:
            if r['category'] in s['related_categories']:
                related.append((r['complaint_id'],r['category'],max(0,1-d/250)*max(0,1-days/7)))
        rel=max((x[2] for x in related),default=0.)
        confirmed=[r['complaint_id'] for r,d,days in past if r.get('verified_scenario_id')==key and r.get('verification_status')=='officer_verified']
        hist=0.7 if confirmed else 0.
        category=predictions.get(cat,0.)
        factors={'category':category,'visual':visual,'text':text,'related':rel,'history':hist}
        # Normalize only over available channels; category/contexts cannot alone create a supported hypothesis.
        active={'category':bool(predictions),'visual':bool(present),'text':bool(positive),'related':bool(rel),'history':bool(confirmed)}
        denom=sum(WEIGHTS[k] for k,v in active.items() if v)
        base=sum(WEIGHTS[k]*factors[k] for k,v in active.items() if v)/denom if denom else 0.
        penalty=min(.75,.45*len(contradicting)+.12*len(opposed))
        score=max(0.,min(1.,base+min(.25,.15*len(supporting))-penalty))
        direct=max(visual,text,0.85 if supporting else 0.)
        # Confirmed contradictions block strong support but alternatives can still be shown.
        if contradicting: score=min(score,.25)
        evidence=[{'type':'visual','label':v,'model_score':round(sc,3)} for v,sc in matched]
        if best[0]>=.32: evidence.append({'type':'text_similarity','resident_excerpt':best[1],'matched_cue':best[2],'similarity':round(best[0],3),'note':'Similarity, not entailment'})
        evidence += [{'type':'verified_observation','observation':x} for x in supporting]
        evidence += [{'type':'nearby_category','complaint_id':i,'category':c,'context_weight':round(w,3)} for i,c,w in related if w>0]
        evidence += [{'type':'historical_verified_hypothesis','complaint_id':i} for i in confirmed]
        results.append({'scenario_id':key,'category':cat,'root_cause':s['root_cause'],'matching_score':round(100*score,2),'direct_signal':round(direct,3),'supporting_evidence':evidence,'contradicting_evidence':contradicting,'weakening_evidence':['Human-reviewed absence: '+v+' (not necessarily disproof)' for v in opposed], 'missing_evidence':{'visual_not_observed':missing,'inspection_not_verified':[x for x in s['supporting_evidence'] if x not in supporting]},'potential_consequences':s['consequences'],'severity_indicators_to_check':s['severity_indicators'],'recommended_investigation':s['recommended_investigation'],'recommended_actions':s['recommended_actions'],'responsible_department':s['responsible_department'],'references':s['references'],'factor_scores':{k:round(v,3) for k,v in factors.items()},'has_verified_contradiction':bool(contradicting)})
    results.sort(key=lambda r:(-r['matching_score'],-r['direct_signal'],r['scenario_id']))
    eligible=[r for r in results if r['direct_signal']>=MIN_SIGNAL and not r['has_verified_contradiction']]
    top=eligible[:3]
    status='hypotheses_available' if top else 'insufficient_evidence'
    if top and len(top)>1 and top[0]['matching_score']-top[1]['matching_score']<5: warnings.append('Leading hypotheses are close; do not treat ordering as decisive.')
    if predictions and top and top[0]['category']!=max(predictions,key=predictions.get): warnings.append('Evidence suggests a different category from the top classifier prediction; review classification.')
    return {'complaint_id':current.get('complaint_id'),'status':status,'score_type':'heuristic evidence matching index (0–100), not probability','similarity_backend':sim.name,'hypotheses':top,'additional_candidates_for_review': [r for r in results if r['has_verified_contradiction'] and r['direct_signal']>=MIN_SIGNAL][:3], 'warnings':warnings,'uncertain_observations':sorted(set(uncertain)),'context_counts':{'nearby':len(nearby),'history':len(past)},'next_step':'Officer inspection required. Collect missing evidence; do not treat hypotheses as confirmed causes.' if top else 'Request clearer photos, detailed description or qualified inspection before ranking causes.'}

def main():
    p=argparse.ArgumentParser(); p.add_argument('input',type=Path); p.add_argument('--semantic',action='store_true'); p.add_argument('--output',type=Path); args=p.parse_args()
    payload=json.loads(args.input.read_text(encoding='utf-8'))
    result=rank_hypotheses(payload,similarity=SemanticSimilarity() if args.semantic else LexicalSimilarity())
    text=json.dumps(result,indent=2,ensure_ascii=False)
    if args.output: args.output.write_text(text+'\n',encoding='utf-8')
    else: print(text)
if __name__=='__main__': main()
