"""ScamShield model: word + char TF-IDF + red-flag features -> logistic regression.

Why this design:
- char n-grams survive Hinglish spelling variants and obfuscation (K.Y.C, @ccount)
  and work for Devanagari Hindi too
- logistic regression is fast and explainable: every word's push toward
  "scam" can be shown in the UI
- three classes, not two: safe, promo (ordinary advertising) and scam, so an
  Airtel or Flipkart offer isn't called a scam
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
    "family_emergency": "'New number' / family emergency",
    "customer_care": "Fake customer care / remote access",
    "malicious_app": "Malicious app (APK) download",
    "challan_fastag": "Fake traffic challan / FASTag",
    "account_update": "Fake payment or account update",
    "govt_scheme": "Fake government scheme",
}
CLASSES = ("safe", "promo", "scam")

# Everyday filler words (English and Hinglish). They can carry weight inside the model, but
# highlighting them as "suspicious" to a user would look wrong, so explanations skip them.
FILLER = frozenset("""
a an the and or but if of to in on at by for from with as is are was were be been being am it its this that these
those you your yours we our us i me my he she they them his her their there here what which who whom when where
why how all any some no not only just so than too very can will would should could may might must do does did done
has have had having get got please pls ok okay hi hello dear sir madam mam ji now today then also up out into over
hai hain ho hu hoon tha thi the ka ki ke ko se me mein par pe aur ya bhi to toh na nahi hi kar karo kare karein
karne kiya liye lie wala wali wale ye yeh wo woh is us aap aapka aapki aapke apna apni apne tum tumhara mera meri
mere hum hamara kya kab kaise kahan abhi jab tab sab kuch bahut ek do teen
""".split())
INTERNAL_TOKENS = ("urltoken", "phonetoken", "moneytoken")


def _clean(t: str) -> str:
    t = t.lower()
    t = re.sub(r"https?://\S+|www\.\S+|\b\S+\.(xyz|top|online|click|site|info)\S*", " URLTOKEN ", t)
    t = re.sub(r"(\+91)?[6-9]\d{9}", " PHONETOKEN ", t)
    t = re.sub(r"(rs\.?|inr|₹)\s?[\d,]+", " MONEYTOKEN ", t)
    return t


class ScamShield:
    version = "3.1.0"

    def __init__(self, kind: str = "logreg"):
        self.kind = kind
        # the default token pattern splits Hindi words at vowel signs (they aren't \w), so include the
        # whole Devanagari block
        self.word = TfidfVectorizer(preprocessor=_clean, ngram_range=(1, 2), min_df=2, sublinear_tf=True,
                                    token_pattern=r"(?u)[\w\u0900-\u097F]{2,}")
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
        """labels: "safe", "promo" or "scam" for each text."""
        texts = list(texts)
        labels = np.asarray(labels)
        X = self._X(texts, fit=True)
        self.clf.fit(X, labels)
        self.classes_ = [str(c) for c in self.clf.classes_]
        scam_idx = np.where(labels == "scam")[0]
        self.cat.fit(X[scam_idx], np.asarray(categories)[scam_idx])
        return self

    # ---------------------------------------------------------------- inference
    def class_proba(self, texts) -> np.ndarray:
        """Probabilities as columns in CLASSES order (a missing class gets 0)."""
        P = self.clf.predict_proba(self._X(list(texts)))
        out = np.zeros((P.shape[0], len(CLASSES)))
        for j, c in enumerate(self.classes_):
            out[:, CLASSES.index(c)] = P[:, j]
        return out

    def predict_proba(self, texts):
        """Probability that each text is a scam."""
        return self.class_proba(texts)[:, CLASSES.index("scam")]

    def predict_label(self, texts) -> np.ndarray:
        return np.array(CLASSES)[self.class_proba(texts).argmax(axis=1)]

    def predict_category(self, texts):
        return self.cat.predict(self._X(list(texts)))

    def analyze(self, text: str, threshold: float = 0.5) -> dict:
        X = self._X([text])
        probs = self.class_proba([text])[0]
        p_model = float(probs[CLASSES.index("scam")])
        link_reports = links.analyze_text_links(text)
        max_link = max((lr["risk"] for lr in link_reports), default=0)
        # fusion: a clearly dangerous link raises the score even if the wording looks calm
        p = p_model
        if max_link >= 60:
            p = max(p, 0.5 + 0.5 * p_model, min(0.9, max_link / 100))
        flags = redflags.detect(text)
        if p >= threshold:
            verdict = "scam"
        elif p >= 0.3:
            verdict = "suspicious"
        elif probs[CLASSES.index("promo")] > probs[CLASSES.index("safe")]:
            verdict = "promo"  # ordinary advertising: annoying, not dangerous
        else:
            verdict = "safe"
        cat = str(self.cat.predict(X)[0]) if verdict in ("scam", "suspicious") else None
        return {
            "text": text,
            "scam_probability": round(p, 4),
            "model_probability": round(p_model, 4),
            "probabilities": {c: round(float(v), 4) for c, v in zip(CLASSES, probs)},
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
        coef = self.scam_coef()[: len(self.word.vocabulary_)]
        contrib = w.multiply(coef).tocoo()
        vocab = self.word.get_feature_names_out()
        def meaningful(term: str) -> bool:
            words = term.split()
            return (not any(tok in term.lower() for tok in INTERNAL_TOKENS)
                    and not all(w in FILLER for w in words) and len(term) > 2)

        items = sorted(((i, v) for i, v in zip(contrib.col, contrib.data) if meaningful(str(vocab[i]))),
                       key=lambda x: -abs(x[1]))[:k]
        return [{"term": str(vocab[i]), "weight": round(float(v), 3)} for i, v in items if abs(v) > 0.02]

    def scam_coef(self) -> np.ndarray:
        """Weights pushing toward "scam" (logistic regression only)."""
        coef = self.clf.coef_
        if coef.shape[0] == 1:  # two classes: sklearn keeps one row, for classes_[1]
            return coef[0] if self.classes_[1] == "scam" else -coef[0]
        return coef[self.classes_.index("scam")]

    # ---------------------------------------------------------------- io
    def save(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)

    @staticmethod
    def load(path: str | Path) -> "ScamShield":
        return joblib.load(path)
