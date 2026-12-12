"""Link analyzer: scores how risky a URL looks, without visiting it.

Checks typo-squatted brands (sbl-bank, paytrn), shady TLDs, shorteners, raw IPs,
punycode, '@' tricks, deep subdomains and missing HTTPS.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

URL_RX = re.compile(
    r"((?:https?://|www\.)[^\s<>\"']+|\b[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.(?:com|in|net|org|xyz|top|online|click|site|info|"
    r"ly|gd|me|co|io|live|buzz|cc|app|shop|link)(?:/[^\s<>\"']*)?)",
    re.IGNORECASE,
)

OFFICIAL = {
    "sbi": ["sbi.co.in", "onlinesbi.sbi", "sbi.bank.in"],
    "hdfc": ["hdfcbank.com", "hdfc.bank.in"],
    "icici": ["icicibank.com", "icici.bank.in"],
    "axis": ["axisbank.com", "axis.bank.in"],
    "kotak": ["kotak.com"],
    "paytm": ["paytm.com"],
    "phonepe": ["phonepe.com"],
    "amazon": ["amazon.in", "amazon.com"],
    "flipkart": ["flipkart.com"],
    "irctc": ["irctc.co.in"],
    "indiapost": ["indiapost.gov.in"],
    "incometax": ["incometax.gov.in"],
    "netflix": ["netflix.com"],
    "fastag": ["npci.org.in", "ihmcl.co.in"],
    "whatsapp": ["whatsapp.com"],
    "google": ["google.com"],
}
SHADY_TLDS = {"xyz", "top", "online", "click", "site", "info", "buzz", "live", "cc", "shop", "link", "rest", "icu"}
SHORTENERS = {"bit.ly", "tinyurl.com", "cutt.ly", "rb.gy", "t.ly", "is.gd", "shorturl.at", "goo.gl", "ow.ly", "t.co"}
BAIT_WORDS = {"kyc", "verify", "update", "login", "secure", "refund", "reward", "claim", "bonus", "gift", "win", "pay", "otp", "account"}


def _lev(a: str, b: str) -> int:
    if abs(len(a) - len(b)) > 2:
        return 9
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


GLYPHS = [("rn", "m"), ("vv", "w"), ("0", "o"), ("1", "l"), ("3", "e"), ("5", "s"), ("@", "a")]


def _deglyph(t: str) -> str:
    """Undo common look-alike tricks: paytrn -> paytm, amaz0n -> amazon."""
    for a, b in GLYPHS:
        t = t.replace(a, b)
    return t


@dataclass
class LinkReport:
    url: str
    domain: str
    risk: int
    level: str
    reasons: list[str] = field(default_factory=list)
    official: bool = False

    def to_dict(self):
        return self.__dict__.copy()


def find_urls(text: str) -> list[str]:
    seen, out = set(), []
    for m in URL_RX.finditer(text):
        u = m.group(0).rstrip(".,!?)")
        if u.lower() not in seen and "." in u:
            seen.add(u.lower())
            out.append(u)
    return out


def analyze_url(url: str) -> LinkReport:
    raw = url.strip()
    parsed = urlparse(raw if "://" in raw else "http://" + raw)
    host = (parsed.hostname or "").lower()
    domain = host[4:] if host.startswith("www.") else host
    labels = domain.split(".")
    tld = labels[-1] if labels else ""
    reasons: list[str] = []
    risk = 0

    if any(domain == d or domain.endswith("." + d) for ds in OFFICIAL.values() for d in ds) or domain.endswith(".gov.in"):
        return LinkReport(raw, domain, 3, "low", ["Matches an official domain"], official=True)

    if domain in SHORTENERS:
        risk += 35; reasons.append("URL shortener hides the real destination")
    if tld in SHADY_TLDS:
        risk += 30; reasons.append(f"Cheap / high-abuse domain ending (.{tld})")
    is_ip = bool(re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", domain))
    if is_ip:
        risk += 40; reasons.append("Uses a raw IP address instead of a name")
    if "xn--" in domain:
        risk += 35; reasons.append("Punycode: may use look-alike characters")
    if "@" in raw.split("//")[-1].split("/")[0]:
        risk += 30; reasons.append("'@' in address can disguise the real site")
    if len(labels) >= 4 and not is_ip:
        risk += 15; reasons.append("Many sub-domains (e.g. sbi.verify.example.xyz)")
    if domain.count("-") >= 2:
        risk += 10; reasons.append("Several hyphens, common in fake sites")
    if raw.lower().startswith("http://"):
        risk += 10; reasons.append("Not encrypted (http, not https)")

    tokens = [_deglyph(t) for t in re.split(r"[.\-_/]", domain)]
    for brand, ds in OFFICIAL.items():
        if brand in domain:
            risk += 40; reasons.append(f"Mentions '{brand}' but isn't the official {ds[0]}")
            break
        if any(len(t) >= 3 and _lev(t, brand) <= 1 for t in tokens):
            risk += 45; reasons.append(f"Looks like a misspelling of '{brand}' (typo-squatting)")
            break
    bait = sorted({w for w in BAIT_WORDS if w in domain})
    if bait:
        risk += 10 * min(len(bait), 2); reasons.append("Bait words in address: " + ", ".join(bait))

    risk = min(risk, 100)
    level = "high" if risk >= 60 else "medium" if risk >= 30 else "low"
    if not reasons:
        reasons.append("No obvious warning signs (still verify before entering details)")
    return LinkReport(raw, domain, risk, level, reasons)


def analyze_text_links(text: str) -> list[dict]:
    return [analyze_url(u).to_dict() for u in find_urls(text)]
