"""Score the trained model on data/eval/challenge.csv.

The challenge set is 55 hand-written messages that are not built from the training
templates: everyday chats and alerts, ordinary adverts, and scams of every type,
including look-alike safe messages (a friend sharing a new number, a paid challan).

Run after training:  PYTHONPATH=src python scripts/eval_challenge.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from scamshield.model import ScamShield  # noqa: E402

ACCEPT = {"scam": {"scam", "suspicious"}, "safe": {"safe"}, "promo": {"promo"}}


def main() -> int:
    model = ScamShield.load(ROOT / "models" / "scamshield.joblib")
    df = pd.read_csv(ROOT / "data" / "eval" / "challenge.csv")
    right, misses = 0, []
    for text, label in zip(df["text"], df["label"]):
        verdict = model.analyze(text)["verdict"]
        if verdict in ACCEPT[label]:
            right += 1
        else:
            misses.append(f"  expected {label}, got {verdict}: {text[:80]}")
    print(f"challenge set: {right}/{len(df)} correct")
    print("\n".join(misses))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
