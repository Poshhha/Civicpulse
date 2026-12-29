"""Evaluate only independently reviewed cases. Draft labels are never used as truth."""
import argparse,json
from pathlib import Path
from complaint_intelligence.root_cause import rank_hypotheses,SemanticSimilarity,LexicalSimilarity

def main():
    p=argparse.ArgumentParser(); p.add_argument('cases',type=Path); p.add_argument('--semantic',action='store_true'); p.add_argument('--multilingual',action='store_true',help='Use the live officer similarity model'); args=p.parse_args()
    cases=json.loads(args.cases.read_text(encoding='utf-8')); reviewed=[c for c in cases if c.get('reviewed_ids') is not None]
    if not reviewed:
        print('No independently reviewed cases. Metrics not calculated.'); return
    if args.multilingual:
        from backend.ai_service import get_root_similarity
        model = get_root_similarity()
    else:
        model = SemanticSimilarity() if args.semantic else LexicalSimilarity()
    top1=top3=known=unknown=abstain=0
    for c in reviewed:
        x={'complaint_id':c['case_id'],'category':c.get('category'),'description':c.get('description'),'data_origin':'synthetic','image_analysis':{'observations':[{'label':l,'state':'present','score':.9,'source':'simulation'} for l in c.get('labels',[])]}}
        r=rank_hypotheses(x,similarity=model); predicted=[h['scenario_id'] for h in r['hypotheses']]; truth=set(c['reviewed_ids'])
        if truth:
            known+=1; top1+=bool(predicted and predicted[0] in truth); top3+=bool(set(predicted[:3])&truth)
        else:
            unknown+=1; abstain+=not predicted
        print(c['case_id'],predicted,'reviewed:',sorted(truth))
    print(json.dumps({'reviewed_cases':len(reviewed),'answerable_cases':known,'top1_accuracy':top1/known if known else None,'top3_accuracy':top3/known if known else None,'insufficient_cases':unknown,'correct_abstention_rate':abstain/unknown if unknown else None},indent=2))
if __name__=='__main__':main()
