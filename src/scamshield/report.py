"""Turn an analysis into a ready-to-paste fraud report.

Where to report in India (checked Dec 2026):
- Fraud attempted, no money lost: Chakshu on Sanchar Saathi,
  https://sancharsaathi.gov.in/sfc/ (messages from the last 30 days).
  Its form asks for the medium, category, sender number or header, date and
  time, details, and numbers / links mentioned in the message.
- Money already lost: call 1930 (national cyber fraud helpline) at once and
  file at https://cybercrime.gov.in. The sooner, the better the chance of
  freezing the money.

The text is built only from the message and what ScamShield found in it.
Nothing is sent anywhere: the user copies it into the official form.
"""
from __future__ import annotations

from datetime import datetime

CHAKSHU_URL = "https://sancharsaathi.gov.in/sfc/"
CYBERCRIME_URL = "https://cybercrime.gov.in"

# ScamShield type -> closest Chakshu category wording
CHAKSHU_CATEGORY = {
    "kyc_bank": "KYC expiry or update of bank account / payment wallet / SIM / gas connection / electricity connection",
    "bill_disconnect": "KYC expiry or update of bank account / payment wallet / SIM / gas connection / electricity connection",
    "digital_arrest": "Impersonation as Government official / relative",
    "upi_refund": "Online job / lottery / gifts / loan offer",
    "lottery_prize": "Online job / lottery / gifts / loan offer",
    "job_task": "Online job / lottery / gifts / loan offer",
    "loan_app": "Online job / lottery / gifts / loan offer",
    "investment": "Fake investment / trading",
    "delivery_customs": "Any other suspected fraud",
    "otp_theft": "Any other suspected fraud",
    "family_emergency": "Impersonation as Government official / relative",
    "customer_care": "Impersonation as Government official / relative",
    "malicious_app": "Any other suspected fraud",
    "challan_fastag": "Any other suspected fraud",
    "account_update": "KYC expiry or update of bank account / payment wallet / SIM / gas connection / electricity connection",
    "govt_scheme": "Online job / lottery / gifts / loan offer",
}


def build_report(analysis: dict, sender: str = "", received: str = "", medium: str = "SMS") -> dict:
    """Return report text plus the individual fields the Chakshu form asks for."""
    ent = analysis.get("entities", {}) or {}
    numbers = ent.get("phones", []) or []
    upi_ids = ent.get("upi_ids", []) or []
    urls = [lr["url"] for lr in analysis.get("links", [])]
    flags = [f["label"] for f in analysis.get("red_flags", []) if not f.get("safe")]
    category = CHAKSHU_CATEGORY.get(analysis.get("category") or "", "Any other suspected fraud")
    when = received or datetime.now().strftime("%d-%m-%Y %H:%M")
    kind = analysis.get("category_name") or "suspected fraud"

    lines = [
        f"I received a suspected fraud {medium} ({kind}) on {when}"
        + (f" from {sender}." if sender else "."),
        "",
        "Message text:",
        f"\"{analysis.get('text', '').strip()}\"",
        "",
        "Why I believe it is fraud:",
    ]
    lines += [f"- {f}" for f in flags] or ["- It matches a known scam pattern."]
    if numbers:
        lines += ["", "Phone numbers in the message: " + ", ".join(numbers)]
    if upi_ids:
        lines += ["UPI IDs in the message: " + ", ".join(upi_ids)]
    if urls:
        lines += ["Links in the message: " + ", ".join(urls)]
    lines += ["", "I have not shared any OTP, PIN or bank details, and have not made any payment."]

    return {
        "text": "\n".join(lines),
        "fields": {
            "medium": medium,
            "category": category,
            "sender": sender,
            "date_time": when,
            "numbers_mentioned": numbers,
            "urls_mentioned": urls,
        },
        "where": {
            "not_lost_money": {"name": "Chakshu (Sanchar Saathi)", "url": CHAKSHU_URL,
                               "note": "For fraud messages from the last 30 days when no money was lost."},
            "lost_money": {"name": "Call 1930 and file at cybercrime.gov.in", "url": CYBERCRIME_URL,
                           "note": "Do this immediately. The sooner you report, the better the chance of "
                                   "stopping the money."},
        },
    }
