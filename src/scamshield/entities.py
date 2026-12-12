"""Pull out the things a scammer wants you to act on: numbers, UPI IDs, links, amounts."""
from __future__ import annotations

import re

from .links import find_urls

PHONE = re.compile(r"(?<!\d)(?:\+91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
UPI = re.compile(r"\b[a-z0-9.\-_]{2,}@(?:ybl|paytm|okaxis|oksbi|okhdfcbank|okicici|upi|ibl|axl|apl|ptyes|ptsbi)\b", re.I)
AMOUNT = re.compile(r"(?:₹|rs\.?|inr)\s?\d[\d,]*(?:\.\d+)?|\b\d[\d,]*\s?(?:lakh|lac|crore|rupees)\b", re.I)
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.]{2,}\b")


def extract(text: str) -> dict[str, list[str]]:
    upis = sorted(set(m.group(0) for m in UPI.finditer(text)))
    emails = sorted(set(e for e in EMAIL.findall(text) if e not in upis))
    return {
        "phones": sorted(set(re.sub(r"[\s-]", "", p) for p in PHONE.findall(text))),
        "upi_ids": upis,
        "links": find_urls(text),
        "amounts": sorted(set(a.strip() for a in AMOUNT.findall(text))),
        "emails": emails,
    }
