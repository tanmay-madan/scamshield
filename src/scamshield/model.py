"""ScamShield model: word + char TF-IDF + red-flag features -> logistic regression.

Why this design:
- char n-grams survive Hinglish spelling variants and obfuscation (K.Y.C, @ccount)
- logistic regression is fast and explainable: every word's push toward
  "scam" or "safe" can be shown in the UI
- a second classifier predicts the scam *type* (KYC, UPI refund, job task ...)
"""
from __future__ import annotations

import re
from pathlib import Path

import joblib
import numpy as np
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import ComplementNB
from sklearn.svm import LinearSVC

from . import entities, links, redflags

MODEL_KINDS = {
    "logreg": lambda: LogisticRegression(C=4.0, max_iter=3000, class_weight="balanced"),
    "linear_svm": lambda: CalibratedClassifierCV(LinearSVC(C=0.5, class_weight="balanced"), cv=3),
    "naive_bayes": lambda: ComplementNB(alpha=0.3),
}

CATEGORY_NAMES = {
    "kyc_bank": "Fake KYC / bank block",
    "upi_refund": "UPI refund / collect-request trick",
    "lottery_prize": "Fake lottery / prize",
    "job_task": "Fake part-time job / task scam",
    "loan_app": "Fake instant loan / loan-app harassment",
    "delivery_customs": "Fake parcel / customs fee",
    "otp_theft": "OTP theft",
    "bill_disconnect": "Fake electricity / gas disconnection",
    "digital_arrest": "'Digital arrest' / police impersonation",
    "investment": "Fake investment / trading tips",
    "promo_spam": "Promotional spam",
}


def _clean(t: str) -> str:
    t = t.lower()
    t = re.sub(r"https?://\S+|www\.\S+|\b\S+\.(xyz|top|online|click|site|info)\S*", " URLTOKEN ", t)
    t = re.sub(r"(\+91)?[6-9]\d{9}", " PHONETOKEN ", t)
    t = re.sub(r"(rs\.?|inr|₹)\s?[\d,]+", " MONEYTOKEN ", t)
    return t


class ScamShield:
    version = "2.0.0"

    def __init__(self, kind: str = "logreg"):
        self.kind = kind
        self.word = TfidfVectorizer(preprocessor=_clean, ngram_range=(1, 2), min_df=2, sublinear_tf=True)
        self.char = TfidfVectorizer(preprocessor=_clean, analyzer="char_wb", ngram_range=(2, 5), min_df=3,
                                    sublinear_tf=True, max_features=60000)
        self.clf = MODEL_KINDS[kind]()
        self.cat = LogisticRegression(C=4.0, max_iter=3000)
        self.flag_weight = 1.0

    # ---------------------------------------------------------------- features
    def _X(self, texts, fit=False):
        if fit:
            W, C = self.word.fit_transform(texts), self.char.fit_transform(texts)
        else:
            W, C = self.word.transform(texts), self.char.transform(texts)
        F = csr_matrix(np.array([redflags.vector(t) for t in texts], dtype=float) * self.flag_weight)
        return hstack([W, C, F]).tocsr()

    def fit(self, texts, labels, categories):
        texts = list(texts)
        labels = np.asarray(labels)
        X = self._X(texts, fit=True)
        self.clf.fit(X, labels)
        scam_idx = np.where(labels == 1)[0]
        self.cat.fit(X[scam_idx], np.asarray(categories)[scam_idx])
        return self

    # ---------------------------------------------------------------- inference
    def predict_proba(self, texts):
        return self.clf.predict_proba(self._X(list(texts)))[:, 1]

    def predict_category(self, texts):
        return self.cat.predict(self._X(list(texts)))

    def analyze(self, text: str, threshold: float = 0.5) -> dict:
        X = self._X([text])
        p_model = float(self.clf.predict_proba(X)[0, 1])
        link_reports = links.analyze_text_links(text)
        max_link = max((lr["risk"] for lr in link_reports), default=0)
        # fusion: a clearly dangerous link raises the score even if the wording looks calm
        p = p_model
        if max_link >= 60:
            p = max(p, 0.5 + 0.5 * p_model, min(0.9, max_link / 100))
        flags = redflags.detect(text)
        verdict = "scam" if p >= threshold else ("suspicious" if p >= 0.3 else "safe")
        cat = str(self.cat.predict(X)[0]) if verdict != "safe" else None
        return {
            "text": text,
            "scam_probability": round(p, 4),
            "model_probability": round(p_model, 4),
            "verdict": verdict,
            "risk_score": int(round(p * 100)),
            "category": cat,
            "category_name": CATEGORY_NAMES.get(cat) if cat else None,
            "red_flags": flags,
            "top_words": self.word_contributions(text) if self.kind == "logreg" else [],
            "links": link_reports,
            "entities": entities.extract(text),
            "model": {"kind": self.kind, "version": self.version},
        }

    def word_contributions(self, text: str, k: int = 8) -> list[dict]:
        """Words (from the word TF-IDF block) that pushed the score most, with sign."""
        w = self.word.transform([text])
        coef = self.clf.coef_[0][: len(self.word.vocabulary_)]
        contrib = w.multiply(coef).tocoo()
        vocab = self.word.get_feature_names_out()
        items = sorted(zip(contrib.col, contrib.data), key=lambda x: -abs(x[1]))[:k]
        return [{"term": str(vocab[i]), "weight": round(float(v), 3)} for i, v in items if abs(v) > 0.01]

    # ---------------------------------------------------------------- io
    def save(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path: str | Path) -> "ScamShield":
        return joblib.load(path)
