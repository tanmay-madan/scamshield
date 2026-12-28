"""Train ScamShield, compare models, and write an honest evaluation report.

Labels: safe, promo (ordinary advertising) or scam.

Evaluation sets
  1. india_unseen_templates  synthetic Indian messages from templates never seen in training (5 hold-outs)
  2. real_india_test         REAL Indian SMS (JuniorAlive collection, relabelled), held-out 40%,
                             split so near-identical messages never sit on both sides
  3. sms_spam_test           real SMS Spam Collection (UK), held-out 20%
  4. handwritten             messages written by hand, separate from any template

Outputs
  models/scamshield.joblib   production model (logistic regression: best accuracy/explainability trade-off)
  reports/metrics.json       all numbers
  reports/insights.json      what the web UI's "Model" page shows

Usage:  python -m scamshield.train
"""
from __future__ import annotations

import json
import random
import re
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import (accuracy_score, brier_score_loss, confusion_matrix, f1_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import GroupShuffleSplit, train_test_split

from .model import CATEGORY_NAMES, CLASSES, MODEL_KINDS, ScamShield

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
MODEL_PATH = ROOT / "models" / "scamshield.joblib"
REPORTS = ROOT / "reports"
PRODUCTION_KIND = "logreg"


# ------------------------------------------------------------------ data
# UK spam in the SMS Spam Collection is mostly prize / premium-rate scams or ads
SMS_SCAM = re.compile(r"(?i)\b(?:won|winner|win a|prize|claim|award(?:ed)?|guaranteed|selected (?:to|for)|unclaimed|urgent|"
                      r"bonus caller|cash|account statement|landline|valid \d+ ?hrs)\b")
REAL_CATEGORY = {"fake job / prize lure": "job_task", "stock-tip scam group: lure message": "investment"}


def load_sms() -> pd.DataFrame:
    df = pd.read_csv(DATA / "raw" / "sms.tsv", sep="\t", names=["label", "text"])
    spam = df["label"] == "spam"
    scam = spam & df["text"].str.contains(SMS_SCAM)
    df["label"] = np.where(scam, "scam", np.where(spam, "promo", "safe"))
    df["category"] = np.where(scam, "lottery_prize", df["label"])
    df["source"] = "sms_spam_collection"
    return df


def load_india() -> pd.DataFrame:
    csv = DATA / "processed" / "india.csv"
    if not csv.exists():
        import subprocess
        subprocess.run([sys.executable, str(DATA / "generate_india.py"), "--n", "9000", "--out", str(csv)], check=True)
    df = pd.read_csv(csv)
    df["label"] = np.where(df["label"] == 1, "scam", np.where(df["category"] == "promo", "promo", "safe"))
    return df


def load_real() -> pd.DataFrame:
    """Real Indian SMS, relabelled by data/label_real.py (rows it left out are dropped)."""
    csv = DATA / "real" / "india_real_labeled.csv"
    if not csv.exists():
        import subprocess
        subprocess.run([sys.executable, str(DATA / "label_real.py")], check=True)
    df = pd.read_csv(csv).dropna(subset=["label"])
    df["category"] = [REAL_CATEGORY.get(r, lab) for r, lab in zip(df["reason"], df["label"])]
    df["source"] = "real_india"
    return df[["text", "label", "category", "source"]].reset_index(drop=True)


def near_duplicate_key(text: str) -> str:
    """Same key for messages that differ only in numbers, links or the tail (e.g. repeated Airtel offers)."""
    t = re.sub(r"https?://\S+|\b\S+\.(in|com|ly|co|me)/\S*", "U", text.lower())
    t = re.sub(r"\d+", "#", t)
    return re.sub(r"\W+", " ", t).strip()[:40]


def split_real(real: pd.DataFrame, seed: int = 7):
    """60/40 split where near-duplicate messages always land on the same side."""
    groups = real["text"].map(near_duplicate_key)
    tr, te = next(GroupShuffleSplit(n_splits=1, test_size=0.4, random_state=seed).split(real, groups=groups))
    return real.iloc[tr], real.iloc[te]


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
    """Scam vs not-scam scores. y: class labels or 0/1; p: probability of scam."""
    y = np.asarray([int(v == "scam") if isinstance(v, str) else int(v) for v in y])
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


def three_class(model: ScamShield, df: pd.DataFrame) -> dict:
    """safe / promo / scam accuracy, plus the two mistakes users notice most."""
    pred = model.predict_label(df["text"])
    y = df["label"].values
    promo, safe = y == "promo", y == "safe"
    return {
        "n": int(len(y)),
        "accuracy": round(accuracy_score(y, pred), 4),
        "macro_f1": round(f1_score(y, pred, average="macro", labels=list(CLASSES), zero_division=0), 4),
        "ads_called_scam": round(float(np.mean(pred[promo] == "scam")), 4) if promo.any() else None,
        "normal_called_scam": round(float(np.mean(pred[safe] == "scam")), 4) if safe.any() else None,
        "confusion": {"labels": list(CLASSES),
                      "matrix": confusion_matrix(y, pred, labels=list(CLASSES)).tolist()},
    }


def _mean_std(runs, keys):
    return {k: {"mean": round(float(np.mean([r[k] for r in runs])), 4),
                "std": round(float(np.std([r[k] for r in runs])), 4)} for k in keys}


# ------------------------------------------------------------------ evaluation
def evaluate_kind(kind, india, sms_tr, sms_te, real_tr, real_te, hand, seeds=range(5)):
    runs, cat_acc = [], []
    for seed in seeds:
        tr, te = split_by_template(india, seed=seed)
        d = pd.concat([tr, sms_tr, real_tr], ignore_index=True)
        m = ScamShield(kind).fit(d["text"], d["label"], d["category"])
        runs.append(scores(te["label"].values, m.predict_proba(te["text"])))
        st = te[te["label"] == "scam"]
        cat_acc.append(accuracy_score(st["category"], m.predict_category(st["text"])))
    tr, _ = split_by_template(india, seed=0)
    d = pd.concat([tr, sms_tr, real_tr], ignore_index=True)
    m = ScamShield(kind).fit(d["text"], d["label"], d["category"])
    t0 = time.perf_counter()
    p_sms = m.predict_proba(sms_te["text"])
    latency_ms = (time.perf_counter() - t0) / len(sms_te) * 1000
    return {
        "india_unseen_templates_5_splits": _mean_std(runs, ["accuracy", "precision", "recall", "f1", "brier"]),
        "india_category_accuracy": {"mean": round(float(np.mean(cat_acc)), 4), "std": round(float(np.std(cat_acc)), 4)},
        "real_india_test": {**three_class(m, real_te), "scam_vs_rest": scores(real_te["label"].values,
                                                                               m.predict_proba(real_te["text"]))},
        "sms_spam_test": {**scores(sms_te["label"].values, p_sms), "three_class": three_class(m, sms_te)},
        "handwritten": scores(hand["label"].values, m.predict_proba(hand["text"])),
        "latency_ms_per_message": round(latency_ms, 3),
    }


def real_data_effect(india, sms_tr, real_tr, real_te) -> dict:
    """What the real data and the promo class each add, measured on the real hold-out."""
    tr, _ = split_by_template(india, seed=0)
    out = {}
    without = ScamShield().fit(*_cols(pd.concat([tr, sms_tr], ignore_index=True)))
    out["without_real_data"] = three_class(without, real_te)
    # v2 behaviour: two classes, adverts counted as scams
    two = pd.concat([tr, sms_tr, real_tr], ignore_index=True).assign(
        label=lambda d: np.where(d["label"] == "safe", "safe", "scam"))
    v2 = ScamShield().fit(*_cols(two))
    pred = v2.predict_label(real_te["text"])
    promo = real_te["label"].values == "promo"
    out["two_class_v2"] = {"ads_called_scam": round(float(np.mean(pred[promo] == "scam")), 4)}
    return out


def _cols(d: pd.DataFrame):
    return d["text"], d["label"], d["category"]


def train_and_save() -> ScamShield:
    """Fit the production model on all data and save it. Used by the API on first run."""
    india, sms, real = load_india(), load_sms(), load_real()
    d = pd.concat([india, sms, real], ignore_index=True)
    model = ScamShield(PRODUCTION_KIND).fit(d["text"], d["label"], d["category"])
    model.save(MODEL_PATH)
    return model


def main():
    india, sms, real = load_india(), load_sms(), load_real()
    hand = pd.read_csv(DATA / "eval" / "handwritten.csv")
    sms_tr, sms_te = train_test_split(sms, test_size=0.2, stratify=sms["label"], random_state=7)
    real_tr, real_te = split_real(real)

    comparison = {}
    for kind in MODEL_KINDS:
        print(f"evaluating {kind} ...")
        comparison[kind] = evaluate_kind(kind, india, sms_tr, sms_te, real_tr, real_te, hand)
    print("measuring the effect of real data ...")
    effect = real_data_effect(india, sms_tr, real_tr, real_te)

    # confusion matrix + per-category accuracy for the production model (split 0)
    tr, te = split_by_template(india, seed=0)
    d = pd.concat([tr, sms_tr, real_tr], ignore_index=True)
    m = ScamShield(PRODUCTION_KIND).fit(d["text"], d["label"], d["category"])
    both = pd.concat([te, sms_te], ignore_index=True)
    y_both = (both["label"] == "scam").astype(int)
    cm = confusion_matrix(y_both, (m.predict_proba(both["text"]) >= 0.5).astype(int)).tolist()
    st = te[te["label"] == "scam"]
    pred_cat = m.predict_category(st["text"])
    per_cat = {c: round(float(np.mean(pred_cat[st["category"].values == c] == c)), 3)
               for c in sorted(st["category"].unique())}
    errors = [{"text": t, "label": int(y), "p": round(float(p), 3)}
              for t, y, p in zip(hand["text"], hand["label"], m.predict_proba(hand["text"])) if (p >= 0.5) != bool(y)]

    final = train_and_save()
    vocab = final.word.get_feature_names_out()
    coef = final.scam_coef()[: len(vocab)]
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
        "train_size_final": int(len(india) + len(sms) + len(real)),
        "datasets": {"sms_spam_collection": int(len(sms)), "synthetic_india": int(len(india)),
                     "real_india": int(len(real)), "real_india_by_label": real["label"].value_counts().to_dict(),
                     "real_india_test": int(len(real_te)),
                     "handwritten_eval": int(len(hand)), "india_templates": int(india["template_id"].nunique())},
        "comparison": comparison,
        "real_data_effect": effect,
        "confusion_matrix_unseen": {"labels": ["safe", "scam"], "matrix": cm},
        "category_accuracy_unseen": per_cat,
        "handwritten_errors": errors,
    }
    (REPORTS / "metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False))
    insights = {**metrics, "top_scam_terms": top_scam, "top_safe_terms": top_safe,
                "category_names": CATEGORY_NAMES, "version": final.version}
    (REPORTS / "insights.json").write_text(json.dumps(insights, indent=2, ensure_ascii=False))

    print("\nmodel        unseen-acc     unseen-f1  real-acc  real-mF1  ads->scam  sms-f1  hand-acc  ms/msg")
    for k, r in comparison.items():
        u, rl = r["india_unseen_templates_5_splits"], r["real_india_test"]
        print(f"{k:12s} {u['accuracy']['mean']:.3f}±{u['accuracy']['std']:.3f}  {u['f1']['mean']:.3f}      "
              f"{rl['accuracy']:.3f}     {rl['macro_f1']:.3f}     {rl['ads_called_scam']:.3f}      "
              f"{r['sms_spam_test']['f1']:.3f}   {r['handwritten']['accuracy']:.3f}     {r['latency_ms_per_message']}")
    print("effect:", json.dumps(effect, default=str)[:400])


if __name__ == "__main__":
    main()
