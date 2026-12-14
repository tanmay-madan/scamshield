"""Train ScamShield, compare models, and write an honest evaluation report.

Evaluation sets
  1. india_unseen_templates  Indian messages from templates never seen in training (5 different hold-outs)
  2. sms_spam_test           real SMS Spam Collection, held-out 20%
  3. handwritten             messages written by hand, separate from any template

Outputs
  models/scamshield.joblib   production model (logistic regression: best accuracy/explainability trade-off)
  reports/metrics.json       all numbers
  reports/insights.json      what the web UI's "Model" page shows

Usage:  python -m scamshield.train
"""
from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import (accuracy_score, brier_score_loss, confusion_matrix, f1_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import train_test_split

from .model import CATEGORY_NAMES, MODEL_KINDS, ScamShield

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
MODEL_PATH = ROOT / "models" / "scamshield.joblib"
REPORTS = ROOT / "reports"
PRODUCTION_KIND = "logreg"


# ------------------------------------------------------------------ data
def load_sms() -> pd.DataFrame:
    df = pd.read_csv(DATA / "raw" / "sms.tsv", sep="\t", names=["label", "text"])
    df["label"] = (df["label"] == "spam").astype(int)
    df["category"] = np.where(df["label"] == 1, "promo_spam", "safe")
    df["source"] = "sms_spam_collection"
    return df


def load_india() -> pd.DataFrame:
    csv = DATA / "processed" / "india.csv"
    if not csv.exists():
        import subprocess
        subprocess.run([sys.executable, str(DATA / "generate_india.py"), "--n", "7000", "--out", str(csv)], check=True)
    return pd.read_csv(csv)


def split_by_template(df: pd.DataFrame, seed: int = 7):
    """Hold out 1 template per scam category and 25% of safe templates."""
    rng = random.Random(seed)
    held = []
    for cat, g in df.groupby("category"):
        tids = sorted(g["template_id"].unique())
        k = max(1, round(len(tids) * 0.25)) if cat == "safe" else 1
        held += rng.sample(tids, k)
    mask = df["template_id"].isin(held)
    return df[~mask], df[mask]


def scores(y, p, thr=0.5) -> dict:
    yhat = (p >= thr).astype(int)
    out = {
        "n": int(len(y)),
        "accuracy": round(accuracy_score(y, yhat), 4),
        "precision": round(precision_score(y, yhat, zero_division=0), 4),
        "recall": round(recall_score(y, yhat, zero_division=0), 4),
        "f1": round(f1_score(y, yhat, zero_division=0), 4),
        "brier": round(brier_score_loss(y, p), 4),
    }
    if len(set(y)) > 1:
        out["roc_auc"] = round(roc_auc_score(y, p), 4)
    return out


def _mean_std(runs, keys):
    return {k: {"mean": round(float(np.mean([r[k] for r in runs])), 4),
                "std": round(float(np.std([r[k] for r in runs])), 4)} for k in keys}


# ------------------------------------------------------------------ evaluation
def evaluate_kind(kind, india, sms_tr, sms_te, hand, seeds=range(5)):
    runs, cat_acc = [], []
    for seed in seeds:
        tr, te = split_by_template(india, seed=seed)
        d = pd.concat([tr, sms_tr], ignore_index=True)
        m = ScamShield(kind).fit(d["text"], d["label"], d["category"])
        runs.append(scores(te["label"].values, m.predict_proba(te["text"])))
        st = te[te["label"] == 1]
        cat_acc.append(accuracy_score(st["category"], m.predict_category(st["text"])))
    tr, _ = split_by_template(india, seed=0)
    d = pd.concat([tr, sms_tr], ignore_index=True)
    m = ScamShield(kind).fit(d["text"], d["label"], d["category"])
    t0 = time.perf_counter()
    p_sms = m.predict_proba(sms_te["text"])
    latency_ms = (time.perf_counter() - t0) / len(sms_te) * 1000
    return {
        "india_unseen_templates_5_splits": _mean_std(runs, ["accuracy", "precision", "recall", "f1", "brier"]),
        "india_category_accuracy": {"mean": round(float(np.mean(cat_acc)), 4), "std": round(float(np.std(cat_acc)), 4)},
        "sms_spam_test": scores(sms_te["label"].values, p_sms),
        "handwritten": scores(hand["label"].values, m.predict_proba(hand["text"])),
        "latency_ms_per_message": round(latency_ms, 3),
    }


def train_and_save() -> ScamShield:
    """Fit the production model on all data and save it. Used by the API on first run."""
    india, sms = load_india(), load_sms()
    d = pd.concat([india, sms], ignore_index=True)
    model = ScamShield(PRODUCTION_KIND).fit(d["text"], d["label"], d["category"])
    model.save(MODEL_PATH)
    return model


def main():
    india, sms, hand = load_india(), load_sms(), pd.read_csv(DATA / "eval" / "handwritten.csv")
    sms_tr, sms_te = train_test_split(sms, test_size=0.2, stratify=sms["label"], random_state=7)

    comparison = {}
    for kind in MODEL_KINDS:
        print(f"evaluating {kind} ...")
        comparison[kind] = evaluate_kind(kind, india, sms_tr, sms_te, hand)

    # confusion matrix + per-category accuracy for the production model (split 0)
    tr, te = split_by_template(india, seed=0)
    d = pd.concat([tr, sms_tr], ignore_index=True)
    m = ScamShield(PRODUCTION_KIND).fit(d["text"], d["label"], d["category"])
    both = pd.concat([te, sms_te], ignore_index=True)
    cm = confusion_matrix(both["label"], (m.predict_proba(both["text"]) >= 0.5).astype(int)).tolist()
    st = te[te["label"] == 1]
    pred_cat = m.predict_category(st["text"])
    per_cat = {c: round(float(np.mean(pred_cat[st["category"].values == c] == c)), 3)
               for c in sorted(st["category"].unique())}
    errors = [{"text": t, "label": int(y), "p": round(float(p), 3)}
              for t, y, p in zip(hand["text"], hand["label"], m.predict_proba(hand["text"])) if (p >= 0.5) != bool(y)]

    final = train_and_save()
    vocab = final.word.get_feature_names_out()
    coef = final.clf.coef_[0][: len(vocab)]
    # for display, skip stop words and placeholder tokens so the list shows meaningful terms
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS
    analyzer = final.word.build_analyzer()
    india_terms = {t for txt in india["text"] for t in analyzer(txt)}
    keep = [i for i, t in enumerate(vocab)
            if t in india_terms and "token" not in t.lower() and len(t) > 2
            and not all(w in ENGLISH_STOP_WORDS for w in t.split())]
    order = sorted(keep, key=lambda i: coef[i])
    top_scam = [{"term": str(vocab[i]), "weight": round(float(coef[i]), 3)} for i in order[::-1][:15]]
    top_safe = [{"term": str(vocab[i]), "weight": round(float(coef[i]), 3)} for i in order[:15]]

    REPORTS.mkdir(exist_ok=True)
    metrics = {
        "production_model": PRODUCTION_KIND,
        "train_size_final": int(len(india) + len(sms)),
        "datasets": {"sms_spam_collection": int(len(sms)), "synthetic_india": int(len(india)),
                     "handwritten_eval": int(len(hand)), "india_templates": int(india["template_id"].nunique())},
        "comparison": comparison,
        "confusion_matrix_unseen": {"labels": ["safe", "scam"], "matrix": cm},
        "category_accuracy_unseen": per_cat,
        "handwritten_errors": errors,
    }
    (REPORTS / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False))
    insights = {**metrics, "top_scam_terms": top_scam, "top_safe_terms": top_safe,
                "category_names": CATEGORY_NAMES, "version": final.version}
    (REPORTS / "insights.json").write_text(json.dumps(insights, indent=2, ensure_ascii=False))

    print("\nmodel        unseen-acc     unseen-f1  sms-f1  hand-acc  brier   ms/msg")
    for k, r in comparison.items():
        u = r["india_unseen_templates_5_splits"]
        print(f"{k:12s} {u['accuracy']['mean']:.3f}±{u['accuracy']['std']:.3f}  {u['f1']['mean']:.3f}      "
              f"{r['sms_spam_test']['f1']:.3f}   {r['handwritten']['accuracy']:.3f}     {u['brier']['mean']:.3f}  "
              f"{r['latency_ms_per_message']}")


if __name__ == "__main__":
    main()
