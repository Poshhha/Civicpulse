"""Evaluate the trusted teammate artifact against saved held-out CLIP features.
No training or promotion. Joblib files can execute code: load only a trusted file.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import joblib
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score

CATEGORIES = {"blocked_drain","flooding","pothole","illegal_dumping","streetlight_out"}


def evaluate(model, features, labels, splits, paths):
    if features.ndim != 2 or len(features) != len(labels) or len(labels) != len(splits) or len(paths) != len(labels):
        raise ValueError("Invalid dataset shape.")
    if not np.all(np.isfinite(features)) or not np.allclose(np.linalg.norm(features,axis=1),1,atol=.01):
        raise ValueError("Expected finite unit-normalized CLIP embeddings.")
    if set(model.classes_) != CATEGORIES or set(labels) != CATEGORIES:
        raise ValueError("Expected five visual categories; odour requires text.")
    if model.n_features_in_ != features.shape[1]:
        raise ValueError("Feature dimensions do not match trained artifact.")
    if set(splits) != {"train","validation","test"}:
        raise ValueError("Expected train, validation and test splits.")
    seen = {}
    for path, split, vector in zip(paths,splits,features):
        for key in ("path:"+str(path).replace("\\","/").lower(),"feature:"+vector.tobytes().hex()):
            if key in seen and seen[key] != split:
                raise ValueError("Identical path or feature crosses splits.")
            seen[key] = split
    mask = splits == "test"
    y = labels[mask]
    if set(y) != CATEGORIES:
        raise ValueError("Test split must contain all five categories.")
    pred = model.predict(features[mask])
    order = sorted(CATEGORIES)
    return dict(accuracy=float(accuracy_score(y,pred)),macro_f1=float(f1_score(y,pred,labels=order,average="macro",zero_division=0)),
                split_counts={s:int(np.sum(splits==s)) for s in sorted(set(splits))},
                class_order=order,confusion_matrix=confusion_matrix(y,pred,labels=order).tolist(),
                per_class=classification_report(y,pred,labels=order,output_dict=True,zero_division=0),
                limitations=["Saved held-out features only; original image provenance, near-duplicate and training independence must still be checked.",
                             "No comparison to zero-shot CLIP performed; no automatic model promotion."])


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--model",default="photo_ai/models/image_classifier.joblib")
    p.add_argument("--features",default="datasets/images/processed/clip_features.npz")
    p.add_argument("--trusted",action="store_true",help="Confirm artifact came directly from Kishann and is trusted.")
    args=p.parse_args()
    if not args.trusted:
        p.error("Only load a trusted teammate artifact. Add --trusted after confirming its provenance.")
    if not Path(args.model).is_file() or not Path(args.features).is_file():
        p.error("Model or extracted feature file is missing. Ask Kishann for both.")
    with np.load(args.features,allow_pickle=False) as data:
        result=evaluate(joblib.load(args.model),data["features"],data["labels"],data["splits"],data["paths"])
    output=Path(".cache/kishann-evaluation.json")
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2))
    print("Saved",output)

if __name__=="__main__":
    main()
