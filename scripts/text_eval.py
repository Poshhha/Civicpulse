"""Run from root via python -m scripts.text_eval"""
import json, os
from pathlib import Path
from difflib import SequenceMatcher
os.environ.update(HF_HUB_OFFLINE='1', OMP_NUM_THREADS='4')
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix, f1_score
from photo_ai.integration import get_text_model, analyse_complaint

rows=[]
for i,line in enumerate(Path('datasets/demo/text.psv').read_text().splitlines()):
    label,*samples=line.split('|')
    for lang,text in zip(['en','ms','mix'],samples):
        rows.append((min(i%5,2) if i%5<3 else i%5,lang,text,label))
split,lang,text,y=np.array(rows).T
train=split<'3'
val=split=='3'
test=split=='4'
for i,a in enumerate(text):
    for j,b in enumerate(text[:i]):
        if split[i]!=split[j] and not (train[i] and train[j]):
            assert SequenceMatcher(None,a.lower(),b.lower()).ratio()<.90,(a,b)
report={}
def measure(key,p):
    truth=y[test]
    report[key]=classification_report(truth,p,output_dict=True,zero_division=0)
    report[key]['matrix']=confusion_matrix(truth,p,labels=np.unique(y)).tolist()
    for l in ['en','ms','mix']:
        idx=lang[test]==l
        report[key][l]=float(np.mean(truth[idx]==p[idx]))
    print(key,report[key]['accuracy'],report[key]['macro avg']['f1-score'])
measure('runtime',np.array([analyse_complaint(description=t,include_embedding=False)['category'] or 'unknown' for t in text[test]]))
model=get_text_model()
for name,x in [('multilingual',model.model.encode(text.tolist(),normalize_embeddings=True)),
               ('english',np.array([model.embed_text(t) for t in text]))]:
    models=[LogisticRegression(C=c).fit(x[train],y[train]) for c in (.1,1,10)]
    best=max(models,key=lambda m:f1_score(y[val],m.predict(x[val]),average='macro'))
    measure(name,best.predict(x[test]))
    report[name]['C']=best.C
Path('docs/text_eval.json').write_text(json.dumps(report,indent=2))
