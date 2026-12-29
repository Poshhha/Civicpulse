"""Complaint Pattern Finder public interface; no automatic incident merges."""
from functools import lru_cache
from pathlib import Path
import math

def relationship_score(semantic, geographic, temporal, compatibility):
    values=(semantic,geographic,temporal,compatibility)
    if not all(0<=v<=1 for v in values): raise ValueError('All factors must be between 0 and 1')
    return sum(w*v for w,v in zip((.45,.30,.15,.10),values))

@lru_cache(maxsize=2)
def load_engine(path):
    import joblib,sklearn
    from .pattern_finder.features import FEATURES,encoder_for
    bundle=joblib.load(path) # trusted, locally trained artifact only
    m=bundle['metadata']
    if m['feature_order']!=list(FEATURES) or m.get('smoke_only') or m['sklearn_version']!=sklearn.__version__: raise ValueError('Incompatible or test-only model artifact; retrain locally')
    cfg=m['config']; return PatternFinder(bundle['pipeline'],m,encoder_for(cfg['embedding_model'],cfg.get('embedding_revision')))

class PatternFinder:
    def __init__(self,model,metadata,encoder):
        self.model=model; self.meta=metadata; self.encoder=encoder; self.cfg=metadata['config']; self.compat=metadata['compatibility']; self.threshold=metadata['threshold']
        if not 0<=self.threshold<=1: raise ValueError('Invalid threshold')
    def find(self,new_complaint,candidates, *, live_at=None):
        from collections import Counter
        import numpy as np
        from .pattern_finder.features import normalize,parse_time,gate,features,FEATURES
        from .pattern_finder.grouping import complete_link
        try: current=normalize(new_complaint)
        except (ValueError,TypeError,OverflowError) as e: return {'status':'insufficient_evidence','reason':str(e),'related_complaints':[],'groups':[],'nearby_complaints':[]}
        # Historical callers see only records available at report time.
        cutoff = parse_time(live_at if live_at is not None else current['created_at'])
        excluded=Counter(); eligible=[]; seen={current['complaint_id']}; history=[]
        for candidate in candidates or []:
            try: r=normalize(candidate)
            except (ValueError,TypeError,OverflowError): excluded['invalid']+=1; continue
            rid=r['complaint_id']
            if rid in seen: excluded['duplicate_or_self']+=1; continue
            seen.add(rid)
            if parse_time(r['created_at']) > cutoff: excluded['future']+=1; continue
            reason=gate(current,r,self.cfg)
            if reason:
                excluded[reason]+=1
                if reason=='previously_resolved' and parse_time(r['created_at']) <= parse_time(current['created_at']):
                    from .pattern_finder.features import geometry
                    d,h=geometry(current,r)
                    if d<=50 and h<=365*24: history.append(rid)
                continue
            eligible.append(r)
        result={'status':'no_related_complaints','related_complaints':[],'groups':[],'nearby_complaints':[],'excluded':dict(excluded),'eligible_count':len(eligible),'resolved_history_candidate_ids':history,'model_version':self.meta['version'],'model_name':self.meta['model'],'threshold':self.threshold,'score_type':'uncalibrated_model_score','review_required':True}
        if not eligible: result['status']='no_eligible_candidates'; return result
        vectors=self.encoder.vectors(r['description'] for r in [current,*eligible])
        X=np.asarray([features(current,r,vectors,self.compat) for r in eligible]); scores=self.model.predict_proba(X)[:,1]
        accepted=[]; edges={}
        for r,x,s in zip(eligible,X,scores):
            if s<self.threshold: continue
            accepted.append(r); edges[tuple(sorted((current['complaint_id'],r['complaint_id'])))]=float(s)
            result['related_complaints'].append({'complaint':r,'matching_score':float(s),'matching_factors':dict(zip(FEATURES,map(float,x))), 'explanation':[f'Description cosine similarity: {x[0]:.3f}',f'Reported locations are {x[1]:.1f} metres apart',f'Reports are {x[2]:.1f} hours apart', 'Same reported category' if x[3] else 'Different reported categories',f'Heuristic category compatibility: {x[4]:.2f}'],'note':'Potential relationship only; factors are observed inputs, not causal attribution.'})
        result['related_complaints'].sort(key=lambda r:(-r['matching_score'],r['complaint']['complaint_id']))
        # Cap grouping workload; all accepted matches remain in ranked output.
        from itertools import combinations
        group_rows=[r['complaint'] for r in result['related_complaints'][:100]]
        pairlist=[(a,b) for a,b in combinations(group_rows,2) if gate(a,b,self.cfg) is None]
        if pairlist:
            xx=np.asarray([features(a,b,vectors,self.compat) for a,b in pairlist]); ss=self.model.predict_proba(xx)[:,1]
            edges.update({tuple(sorted((a['complaint_id'],b['complaint_id']))):float(s) for (a,b),s in zip(pairlist,ss)})
        ids=[current['complaint_id'],*(r['complaint_id'] for r in group_rows)]; keep=set(ids); edges={k:v for k,v in edges.items() if set(k)<=keep}
        result['groups']=complete_link(ids,edges,self.threshold); result['grouping_truncated']=len(accepted)>100
        result['nearby_complaints']=[r['complaint'] for r in result['related_complaints']]
        if accepted: result['status']='potential_relationships_found'
        return result

def find_related_complaints(new_complaint,candidates, *, live_at=None):
    path=Path(__file__).resolve().parents[1]/'models/pattern_finder/pattern_model.joblib'
    if not path.exists(): return {'status':'model_unavailable','reason':'Train the MiniLM pair classifier first.','related_complaints':[],'groups':[],'nearby_complaints':[]}
    return load_engine(str(path)).find(new_complaint,candidates,live_at=live_at)
