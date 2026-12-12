"""Rule-based red flags. Each flag is human-readable, so the app can say *why*.

Flags are also fed to the ML model as features.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Flag:
    key: str
    label: str
    pattern: re.Pattern
    safe: bool = False  # True = a reassuring sign (e.g. "never share OTP")


def _p(rx: str) -> re.Pattern:
    return re.compile(rx, re.IGNORECASE)


SHADY_TLD = r"\.(xyz|top|online|click|site|info|in\.net|buzz|live|cc)\b"
SHORTENER = r"\b(bit\.ly|tinyurl\.com|cutt\.ly|rb\.gy|t\.ly|is\.gd|shorturl\.at)/"

FLAGS: list[Flag] = [
    Flag("link", "Contains a link", _p(r"(https?://|www\.|\b[a-z0-9-]+\.(com|in|xyz|top|online|click|site|info|ly|gd|net)\b)")),
    Flag("shady_link", "Suspicious or shortened link", _p(f"{SHADY_TLD}|{SHORTENER}")),
    Flag("asks_otp", "Asks you to share an OTP",
         _p(r"(share|send|tell|reply|bata|batao|bata do|forward)\b.{0,30}\b(otp|code)\b|\b(otp|code)\b.{0,30}\b(share|bata|batao|bata do|send|bhej|forward)")),
    Flag("asks_pin", "Asks for your UPI PIN to receive money",
         _p(r"(enter|daal|daaliye|daalo|type)\b.{0,15}\b(upi )?pin\b|\bpin\b.{0,20}\b(receive|accept|paane|daal|daalo|dalke|daal do)")),
    Flag("urgency", "Creates urgency or threats",
         _p(r"\b(blocked|block|suspend|suspended|deactivated|disconnected|freeze|immediately|urgent|turant|abhi|tonight|aaj raat|"
            r"within \d+ ?hrs?|in \d+ ?(hours|hrs|min)|band ho|kat jayega|final notice|expire|arrested|arrest)\b")),
    Flag("money_bait", "Promises prizes, cashback or easy money",
         _p(r"\b(won|win|winner|lottery|lucky draw|prize|jeeta|cashback|guaranteed|double your money|"
            r"earn .{0,15}(day|daily)|roz|daily income|per task|300%|profit)\b")),
    Flag("upfront_fee", "Asks you to pay a fee first",
         _p(r"\b(processing fee|file charge|joining fee|registration fee|customs duty|redelivery fee|gst|"
            r"pay .{0,20}(fee|charge)|invest karna|pehle .{0,20}(invest|pay|bhar))\b")),
    Flag("authority", "Impersonates police / govt / regulator",
         _p(r"\b(cbi|police|trai|cyber ?crime|customs|money laundering|illegal|income tax officer|ed notice)\b")),
    Flag("personal_info", "Asks for bank / Aadhaar / PAN details",
         _p(r"\b(bank details|aadhaar|pan\b|card number|cvv|re-?verify|verify your identity|kyc)\b")),
    Flag("call_number", "Pushes you to call / WhatsApp an unknown number",
         _p(r"\b(call|whatsapp|contact|press \d)\b.{0,20}(\+?91)?[6-9]\d{9}|press \d")),
    Flag("never_share", "Includes a standard 'never share OTP' safety line", _p(r"\b(do not|don't|never) (share|asks?)\b"), safe=True),
]

FLAG_KEYS = [f.key for f in FLAGS]


def detect(text: str) -> list[dict]:
    """Return matched flags with the matched span, for highlighting."""
    hits = []
    for f in FLAGS:
        m = f.pattern.search(text)
        if m:
            hits.append({"key": f.key, "label": f.label, "safe": f.safe, "span": m.span(), "match": m.group(0)})
    # "OTP ... do not share" is a warning, not a request: drop the asks_otp hit
    if any(h["key"] == "never_share" for h in hits):
        hits = [h for h in hits if h["key"] != "asks_otp"]
    return hits


def vector(text: str) -> list[int]:
    keys = {h["key"] for h in detect(text)}
    return [int(k in keys) for k in FLAG_KEYS]
