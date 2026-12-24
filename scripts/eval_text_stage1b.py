r"""Read-only Stage 1B (v3) benchmark for CivicPulse text AI (EN/MS/Manglish priority; Tamil experimental).
Run from repo root on your laptop (uses cached model offline):
  .venv\Scripts\python.exe -m scripts.eval_text_stage1b
Optional: include your own genuine verified complaints CSV:
  .venv\Scripts\python.exe -m scripts.eval_text_stage1b --include-real datasets/evaluation/real_resident_complaints.csv
"""
import argparse
import csv
import json
import os
from collections import defaultdict
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE="1", OMP_NUM_THREADS="4")

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score

from photo_ai.multimodal_classifier import MultimodalClassifier
from photo_ai.text_classifier import TextClassifier


def load_csv_rows(path):
    with Path(path).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load_old_demo_test():
    rows = []
    for i, line in enumerate(Path("datasets/demo/text.psv").read_text(encoding="utf-8").splitlines()):
        label, *samples = line.split("|")
        sp = min(i % 5, 2) if i % 5 < 3 else i % 5
        if sp == 4:
            for lang, text in zip(["en", "ms", "mix"], samples):
                rows.append({
                    "id": f"DEMO-{i}-{lang}",
                    "language": lang,
                    "title": "",
                    "description": text,
                    "expected_category": "" if label == "unknown" else label,
                    "scope_status": "unsupported" if label == "unknown" else "supported",
                    "scenario_tag": "legacy_demo",
                })
    return rows


def clone_classifier(base, *, score_mode="max", include_zh_ta=True):
    clf = TextClassifier.__new__(TextClassifier)
    clf.score_mode = score_mode
    clf.include_zh_ta = include_zh_ta
    clf.model = base.model
    clf.core_category_embeddings = base.core_category_embeddings
    clf.core_negative_embeddings = base.core_negative_embeddings
    clf.category_embeddings = base.core_category_embeddings
    clf.negative_embeddings = base.core_negative_embeddings
    clf.zh_ta_category_embeddings = base.zh_ta_category_embeddings if include_zh_ta else {}
    clf.zh_ta_negative_embeddings = base.zh_ta_negative_embeddings if include_zh_ta else None
    return clf


def evaluate_suite(name, rows, clf):
    fusion = MultimodalClassifier(text_classifier=clf)
    exact_cat = 0
    scope_ok = 0
    flagged = 0
    by_lang = defaultdict(lambda: [0, 0])
    by_scenario = defaultdict(lambda: [0, 0])
    misses = []

    for r in rows:
        exp_cat = (r.get("expected_category") or "").strip() or None
        exp_scope = (r.get("scope_status") or "supported").strip()
        res = fusion.analyse(description=r.get("description") or "", title=r.get("title") or "", include_embedding=False)
        pred_cat = res.get("category")
        pred_scope = res.get("scope_status")

        # Category/abstention match
        ok_cat = pred_cat == exp_cat
        # Scope match (supported and needs_review both count as in-scope)
        if exp_scope == "unsupported":
            ok_scope = pred_scope == "unsupported"
        elif exp_scope == "insufficient_information":
            ok_scope = pred_scope == "insufficient_information"
        else:
            ok_scope = pred_scope in ("supported", "needs_review")

        ok = ok_cat and (ok_scope if exp_cat is None else True)
        exact_cat += int(ok)
        scope_ok += int(ok_scope)
        flagged += int(bool(res.get("review_required")))
        lg = r.get("language") or "unknown"
        sc = r.get("scenario_tag") or "standard"
        by_lang[lg][0] += int(ok)
        by_lang[lg][1] += 1
        by_scenario[sc][0] += int(ok)
        by_scenario[sc][1] += 1

        if not ok:
            tp = res.get("text_prediction") or {}
            misses.append({
                "id": r.get("id"),
                "lang": lg,
                "scenario": sc,
                "expected": exp_cat or exp_scope,
                "got": pred_cat or pred_scope,
                "decision": res.get("decision_method"),
                "score": tp.get("matching_score"),
                "margin": tp.get("top_margin"),
                "title": r.get("title") or "",
                "description": r.get("description") or "",
                "negative_override_blocked": bool(tp.get("negative_override_blocked")),
            })

    total = len(rows)
    acc = exact_cat / total if total else 0.0
    core_langs = ("en", "ms", "manglish", "typo_slang")
    core_ok = sum(by_lang[lg][0] for lg in core_langs if lg in by_lang)
    core_total = sum(by_lang[lg][1] for lg in core_langs if lg in by_lang)
    core_acc = (core_ok / core_total) if core_total else None
    ta_ok, ta_total = by_lang.get("ta", [0, 0])
    print(f"\n[{name}] {exact_cat}/{total} ({acc*100:.1f}%) | scope_ok={scope_ok}/{total} | review_flagged={flagged}/{total}")
    if core_total:
        print(f"  Priority EN/MS/Manglish/typo_slang: {core_ok}/{core_total} ({core_acc*100:.1f}%)" + (f" | Tamil (experimental): {ta_ok}/{ta_total}" if ta_total else ""))
    print("  By language:", " | ".join(f"{lg}: {ok}/{n}" for lg, (ok, n) in sorted(by_lang.items())))
    print("  By scenario:", " | ".join(f"{sc}: {ok}/{n}" for sc, (ok, n) in sorted(by_scenario.items())))
    for m in misses[:15]:
        print(f"  MISS [{m['lang']}|{m['scenario']}] expected={m['expected']} got={m['got']} ({m['decision']}, s={m['score']}, gap={m['margin']}) | {m['title']} // {m['description']}")
    if len(misses) > 15:
        print(f"  ... plus {len(misses)-15} more misses (see docs/text_stage1b_eval.json)")

    return {
        "name": name,
        "correct": exact_cat,
        "total": total,
        "accuracy": round(acc, 4),
        "scope_correct": scope_ok,
        "review_flagged": flagged,
        "priority_core_en_ms_manglish": {
            "correct": core_ok,
            "total": core_total,
            "accuracy": round(core_acc, 4) if core_acc is not None else None,
        },
        "tamil_experimental": {"correct": ta_ok, "total": ta_total},
        "by_language": {lg: {"correct": ok, "total": n} for lg, (ok, n) in sorted(by_lang.items())},
        "by_scenario": {sc: {"correct": ok, "total": n} for sc, (ok, n) in sorted(by_scenario.items())},
        "misses": misses,
    }


def benchmark_trained_head(base, train_val_rows, test_rows):
    def target_label(r):
        cat = (r.get("expected_category") or "").strip()
        if cat:
            return cat
        return (r.get("scope_status") or "unsupported").strip()

    tr = [r for r in train_val_rows if r["split"] == "train"]
    va = [r for r in train_val_rows if r["split"] == "val"]
    te = [r for r in test_rows if (r.get("scenario_tag") or "") not in ("misleading_title", "misleading_title_unsupported_desc", "vague_desc_good_title", "both_vague")]

    def encode_rows(rs):
        texts = [((r.get("title") + ". " if r.get("title") else "") + (r.get("description") or "")).strip() for r in rs]
        return base.model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)

    X_tr, y_tr = encode_rows(tr), np.array([target_label(r) for r in tr])
    X_va, y_va = encode_rows(va), np.array([target_label(r) for r in va])
    X_te, y_te = encode_rows(te), np.array([target_label(r) for r in te])

    candidates = [LogisticRegression(C=c, max_iter=1000).fit(X_tr, y_tr) for c in (0.1, 1.0, 10.0)]
    best = max(candidates, key=lambda clf: f1_score(y_va, clf.predict(X_va), average="macro"))
    preds = best.predict(X_te)
    acc = float(np.mean(preds == y_te))
    macro_f1 = float(f1_score(y_te, preds, average="macro"))
    print(f"\n[EXPERIMENTAL trained LogisticRegression head | C={best.C}] {int(np.sum(preds==y_te))}/{len(te)} ({acc*100:.1f}%) | macro_F1={macro_f1:.3f} (synthetic-only experiment, NOT deployed)")
    return {"C": best.C, "accuracy": round(acc, 4), "macro_f1": round(macro_f1, 4), "total": len(te)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-real", default="", help="Optional path to verified real resident complaints CSV")
    parser.add_argument("--out", default="docs/text_stage1b_eval.json", help="Output JSON report path")
    args = parser.parse_args()

    demo_rows = load_old_demo_test()
    train_val_rows = load_csv_rows("datasets/synthetic/malaysian_text_train_val.csv")
    test_rows = load_csv_rows("datasets/evaluation/malaysian_text_test.csv")

    base = TextClassifier(score_mode="max", include_zh_ta=True)
    core_only = clone_classifier(base, score_mode="max", include_zh_ta=False)
    top2 = clone_classifier(base, score_mode="top2_mean", include_zh_ta=True)

    summary = {
        "demo_test": evaluate_suite("Legacy text.psv test (21)", demo_rows, base),
        "malaysian_test_max_zhta": evaluate_suite("Malaysian test | max | ZH+TA on", test_rows, base),
        "malaysian_test_max_core_only": evaluate_suite("Malaysian test | max | core EN/MS/Manglish only", test_rows, core_only),
        "malaysian_test_top2_zhta": evaluate_suite("Malaysian test | top2_mean | ZH+TA on", test_rows, top2),
        "trained_head_experiment": benchmark_trained_head(base, train_val_rows, test_rows),
    }

    if args.include_real and Path(args.include_real).is_file():
        real_rows = load_csv_rows(args.include_real)
        if real_rows:
            summary["real_resident_eval"] = evaluate_suite("Real resident complaints", real_rows, base)
        else:
            print(f"\n[Real complaints] File {args.include_real} has no data rows yet.")

    # Confirm zero interference between ZH+TA pool and Latin-script EN/MS/Manglish/typo_slang rows
    en_ms_rows = [r for r in test_rows if r["language"] in ("en", "ms", "manglish", "typo_slang")]
    f_on = MultimodalClassifier(text_classifier=base)
    f_off = MultimodalClassifier(text_classifier=core_only)
    diffs = 0
    for r in en_ms_rows:
        a = f_on.analyse(description=r["description"], title=r["title"], include_embedding=False)
        b = f_off.analyse(description=r["description"], title=r["title"], include_embedding=False)
        if a["category"] != b["category"] or a["scope_status"] != b["scope_status"] or (a["text_prediction"] or {}).get("matching_score") != (b["text_prediction"] or {}).get("matching_score"):
            diffs += 1
    summary["latin_script_zhta_interference_count"] = diffs
    print(f"\n[Safety check] EN/MS/Manglish rows changed by ZH+TA pool: {diffs}/{len(en_ms_rows)} (target: 0)")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved detailed report to: {out_path}")


if __name__ == "__main__":
    main()
