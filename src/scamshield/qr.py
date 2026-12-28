"""UPI QR-code scam check.

The most important fact, and the one scammers rely on people not knowing:
scanning a UPI QR code and entering your PIN always SENDS money. A QR code
can never put money into your account. So a QR that promises a refund,
cashback, prize or "payment for your OLX item" is a scam by design.

This module decodes the QR image (zxing-cpp), reads the UPI payment link
inside it (upi://pay?pa=...&pn=...&am=...) and explains what scanning it
would really do. Nothing is paid or contacted: the link is only read.
"""
from __future__ import annotations

import io
import re
from urllib.parse import parse_qs, unquote, urlparse

from . import links

# Words that make a QR sound like it gives you money
RECEIVE_LURE = re.compile(
    r"(?i)\b(refund|cash ?back|prize|reward|lottery|winning|winner|bonus|gift|receive|credit(ed)?|"
    r"kyc|verify|verification|claim|lucky)\b|पाने|इनाम|रिफंड|कैशबैक"
)
# Names scammers put in the payee field to look official
BRANDS = re.compile(
    r"(?i)\b(paytm|phone ?pe|g ?pay|google|amazon|flipkart|sbi|hdfc|icici|axis|kotak|rbi|npci|bank|"
    r"customer ?care|help ?desk|support|police|cyber|customs|income ?tax|electricity|bijli|"
    r"olx|army|government|govt)\b"
)
# Common UPI handles (the part after @). Others aren't wrong, just less usual.
KNOWN_HANDLES = {
    "ybl", "ibl", "axl", "okaxis", "okhdfcbank", "okicici", "oksbi", "paytm", "ptyes", "ptaxis", "pthdfc",
    "ptsbi", "upi", "apl", "yapl", "rapl", "fbl", "axisbank", "icici", "hdfcbank", "sbi", "kotak", "kmbl",
    "yesbank", "yesbankltd", "idfcbank", "indus", "pnb", "boi", "barodampay", "cnrb", "unionbank",
    "freecharge", "airtel", "jio", "slice", "waaxis", "wahdfcbank", "wasbi", "waicici", "naviaxis", "superyes",
    "timecosmos", "abfspay", "mbk", "ikwik", "aubank", "dbs", "federal", "rbl", "equitas",
}
# Payee IDs that shop QRs from PhonePe, Paytm, BharatPe and Google Pay for Business use
MERCHANT_VPA = re.compile(r"(?i)^(q\d{6,}|paytmqr|bharatpe|bpe)|@okbiz")
MAX_IMAGE_BYTES = 5 * 1024 * 1024


class QRError(ValueError):
    pass


def decode_image(data: bytes) -> list[str]:
    """Return the text of every QR / barcode found in an image."""
    if len(data) > MAX_IMAGE_BYTES:
        raise QRError("Image is larger than 5 MB.")
    try:
        import zxingcpp
        from PIL import Image

        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:  # any decode failure means "not an image"
        raise QRError("This doesn't look like an image file.") from exc
    texts = [r.text for r in zxingcpp.read_barcodes(img.convert("RGB")) if r.text]
    if not texts:
        raise QRError("No QR code found. Try a sharper, straight-on photo with the whole code visible.")
    return texts


def parse_upi(payload: str) -> dict | None:
    """Fields of a upi://pay link, or None if it isn't one."""
    if not payload.lower().startswith("upi://"):
        return None
    u = urlparse(payload)
    q = {k.lower(): unquote(v[0]).strip() for k, v in parse_qs(u.query, keep_blank_values=True).items()}
    amount = None
    if q.get("am"):
        try:
            amount = float(q["am"])
        except ValueError:
            amount = None
    return {
        "action": u.netloc.lower() or "pay",
        "payee_vpa": q.get("pa", ""),
        "payee_name": q.get("pn", ""),
        "amount": amount,
        "currency": q.get("cu", "INR"),
        "note": q.get("tn", ""),
        "merchant_code": q.get("mc", ""),
        "transaction_ref": q.get("tr", ""),
    }


def _rupees(x: float) -> str:
    return f"₹{x:,.2f}".replace(".00", "")


def check_upi(upi: dict) -> dict:
    """Explain what scanning this UPI QR would do and how risky it is."""
    flags = []
    vpa, name, note = upi["payee_vpa"], upi["payee_name"], upi["note"]
    handle = vpa.rsplit("@", 1)[-1].lower() if "@" in vpa else ""
    merchant = (bool(upi["merchant_code"]) and upi["merchant_code"] not in {"0000", "0"}) or bool(MERCHANT_VPA.search(vpa))
    to_whom = f"{name} ({vpa})" if name else vpa or "an unknown UPI ID"
    amount = f"{_rupees(upi['amount'])} " if upi["amount"] else "money "
    meaning = f"Scanning this and entering your PIN SENDS {amount}from your account to {to_whom}."

    lure = RECEIVE_LURE.search(f"{name} {note}")
    if lure:
        flags.append({"key": "receive_lure", "severity": "high",
                      "label": f"Says you will get money (\"{lure.group(0)}\"), but scanning a QR can only pay out"})
    brand = BRANDS.search(name)
    if brand and not merchant:  # banks and brands use registered merchant QRs
        flags.append({"key": "impersonation", "severity": "high",
                      "label": f"Name claims to be \"{brand.group(0)}\" but the money goes to a personal UPI ID"})
    if upi["amount"]:
        amt = _rupees(upi["amount"])
        if merchant:  # shops fill in the bill amount; that's normal
            flags.append({"key": "preset_amount", "severity": "info",
                          "label": f"The shop filled in the amount: {amt}. Check it matches your bill"})
        else:
            sev = "high" if upi["amount"] >= 10_000 else "medium" if upi["amount"] >= 2_000 else "info"
            flags.append({"key": "preset_amount", "severity": sev, "label": f"The amount is already filled in: {amt}"})
    if upi["action"] == "collect":
        flags.append({"key": "collect", "severity": "high", "label": "It is a payment request to take money from you"})
    if not vpa or "@" not in vpa:
        flags.append({"key": "no_vpa", "severity": "medium", "label": "No valid UPI ID inside the code"})
    elif not re.fullmatch(r"[a-z][a-z0-9.]{1,30}", handle):
        flags.append({"key": "odd_handle", "severity": "medium", "label": f"Malformed UPI handle \"@{handle}\""})
    elif handle not in KNOWN_HANDLES and not merchant:  # new banks and apps add handles all the time
        flags.append({"key": "odd_handle", "severity": "info", "label": f"Less common UPI handle \"@{handle}\""})
    if not merchant and re.search(r"\d{6,}", vpa.split("@")[0]):
        flags.append({"key": "number_vpa", "severity": "info",
                      "label": "The UPI ID is a phone number or long number: a person, not a shop"})
    if merchant:
        flags.append({"key": "merchant", "severity": "info", "label": "Shop (merchant) QR"})

    sev = {f["severity"] for f in flags}
    if "high" in sev:
        verdict = "scam" if lure or brand else "suspicious"
    elif "medium" in sev:
        verdict = "suspicious"
    else:
        verdict = "safe"
    risk = {"scam": 90, "suspicious": 55, "safe": 10}[verdict]
    advice = {
        "scam": "Don't scan or pay. Nobody needs your PIN to send you money. If you already paid, call 1930 now.",
        "suspicious": "Only pay if you started this purchase yourself and the name matches who you're paying.",
        "safe": "Looks like a normal payment QR. Still check the name on the payment screen before entering your PIN.",
    }[verdict]
    return {"kind": "upi", "upi": upi, "meaning": meaning, "verdict": verdict, "risk_score": risk,
            "flags": flags, "advice": advice}


def check_payload(payload: str, model=None) -> dict:
    """Check whatever text a QR contains: a UPI link, a web link or plain text."""
    upi = parse_upi(payload)
    if upi:
        return {"payload": payload, **check_upi(upi)}
    if re.match(r"(?i)^(https?://|www\.)", payload):
        report = links.analyze_url(payload).to_dict()
        verdict = "scam" if report["risk"] >= 60 else "suspicious" if report["risk"] >= 30 else "safe"
        return {"payload": payload, "kind": "link", "link": report, "verdict": verdict,
                "risk_score": int(report["risk"]), "flags": [],
                "meaning": "This QR opens a web page. It doesn't move money by itself.",
                "advice": "Don't enter passwords, card details or OTPs on a page opened from a QR you didn't expect."}
    out = {"payload": payload, "kind": "text", "flags": [], "meaning": "This QR contains plain text."}
    if model is not None:
        r = model.analyze(payload[:2000])
        out.update(verdict=r["verdict"], risk_score=r["risk_score"], analysis=r,
                   advice="Treat any instructions in it like a message from a stranger.")
    else:
        out.update(verdict="safe", risk_score=0, advice="")
    return out


def check_image(data: bytes, model=None) -> dict:
    payloads = decode_image(data)
    results = [check_payload(p, model) for p in payloads[:5]]
    worst = max(results, key=lambda r: r["risk_score"])
    return {"codes_found": len(payloads), "results": results, "verdict": worst["verdict"],
            "risk_score": worst["risk_score"]}
