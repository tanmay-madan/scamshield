"""Relabel the real Indian SMS dataset into safe / promo / scam.

Source: Indian Telecom SMS Spam Collection by JuniorAlive (MIT licence),
https://github.com/junioralive/india-spam-sms-classification
(data/real/spam_ham_india.csv, unchanged).

The source has two labels, ham and spam. Reading the messages showed that
these don't match "is this a scam?":

- most "spam" is ordinary advertising (Airtel, Vi, Shoppers Stop) -> promo
- some "spam" is real OTPs or official warnings from RBI / TRAI / UIDAI -> safe
- a few "spam" rows are real scams (WhatsApp job offers, "winning parcel") -> scam
- hundreds of "ham" rows are messages from a WhatsApp stock-tip group run by
  scammers ("professor", "assistant Rama", "official Bajaj Finserv group").
  Messages that pull people in (add the assistant, check-in rewards, buy the
  stock we recommend) -> scam. Plain chatter from that group can't be judged
  on its own, so it is left out.
- rows whose text was destroyed by bad encoding (???? or Ã°Â...) are left out.

Every row keeps its original label and the reason for its new one, so all
changes can be checked in data/real/india_real_labeled.csv.

    python data/label_real.py
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "real" / "spam_ham_india.csv"
OUT = ROOT / "real" / "india_real_labeled.csv"

BROKEN = re.compile(r"\?{3,}|Ã|Â")
OTP = re.compile(r"(?i)\bOTP\b")
ADVISORY = re.compile(
    r"(?i)-RBI\b|TRAI never|^Beware|Do not respond to|Don'?t click on suspicious|Do not click on suspicious|"
    r"Verify the credentials|UIDAI recommends|sancharsaathi|Dept of Telecom"
)
JOB_SCAM = re.compile(r"(?i)(work online|part.?time job|recruiting).{0,80}(earn|salary|rs|rubles)|earn .{0,25}(a day|per day|every day)")
CHAT_LINK = re.compile(r"(?i)wa\.me/|whatsapp|1vp\.cc")
OTHER_SCAM = re.compile(r"(?i)winning parcel")

STOCK_GROUP = re.compile(
    r"(?i)stock|trading|profit|invest|professor|assistant|\bmaster\b|nifty|sensex|shares?\b|market|"
    r"bajaj finserv|competition|courseware|candlestick|fibonacci|macd|\brsi\b|upper circuit|"
    r"\brama\b|\briya\b|vijay|sohan|anand|arvind"
)
HOOK = re.compile(
    r"(?i)add my assistant|assistant (rama|riya)'?s whatsapp|leave a message with my assistant|"
    r"official group|welcome new members|check-?in|activity rewards|points-based|internal stock|"
    r"only be claimed by members|register the purchase details|"
    r"buy(ing)? (and|&) selling points|waiting for your trading instructions|"
    r"war room|xai international|join me in seizing|purchase \d+ shares|buy \d+ shares|"
    r"i am .{0,40}(assistant|chief|professor)|seize .{0,20}opportunit"
)


def relabel(text: str, label: str) -> tuple[str | None, str]:
    if BROKEN.search(text):
        return None, "text damaged by encoding"
    if label == "spam":
        if OTP.search(text):
            return "safe", "real OTP message"
        if ADVISORY.search(text):
            return "safe", "official safety warning"
        if (JOB_SCAM.search(text) and CHAT_LINK.search(text)) or OTHER_SCAM.search(text):
            return "scam", "fake job / prize lure"
        return "promo", "advertising"
    if STOCK_GROUP.search(text):
        if HOOK.search(text):
            return "scam", "stock-tip scam group: lure message"
        return None, "chatter from a stock-tip scam group (can't be judged alone)"
    return "safe", "normal message"


def main() -> None:
    df = pd.read_csv(SRC).dropna().rename(columns={"Msg": "text", "Label": "source_label"})
    df["text"] = df["text"].str.strip()
    df = df[df["text"].str.len() > 0].drop_duplicates("text").reset_index(drop=True)
    out = df.apply(lambda r: relabel(r.text, r.source_label), axis=1, result_type="expand")
    df["label"], df["reason"] = out[0], out[1]
    df.to_csv(OUT, index=False)
    kept = df.dropna(subset=["label"])
    print(f"{len(df)} unique rows, {len(kept)} kept")
    print(pd.crosstab(df["source_label"], df["label"].fillna("left out")))
    print(df["reason"].value_counts())


if __name__ == "__main__":
    main()
