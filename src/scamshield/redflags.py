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


def _p(rx: str, hindi: str = "") -> re.Pattern:
    """English/Hinglish pattern, optionally OR-ed with a Devanagari one.

    The Devanagari part has no \\b word boundaries: Python treats Hindi vowel
    signs as non-word characters, so \\b would split words in the middle.
    """
    return re.compile(f"(?:{rx})|(?:{hindi})" if hindi else rx, re.IGNORECASE)


SHADY_TLD = r"\.(xyz|top|online|click|site|info|in\.net|buzz|live|cc)\b"
SHORTENER = r"\b(bit\.ly|tinyurl\.com|cutt\.ly|rb\.gy|t\.ly|is\.gd|shorturl\.at)/"

FLAGS: list[Flag] = [
    Flag("link", "Contains a link", _p(r"(https?://|www\.|\b[a-z0-9-]+\.(com|in|xyz|top|online|click|site|info|ly|gd|net)\b)")),
    Flag("shady_link", "Suspicious or shortened link", _p(f"{SHADY_TLD}|{SHORTENER}")),
    Flag("asks_otp", "Asks you to share an OTP",
         _p(r"(share|send|tell|reply|bata|batao|bata do|forward)\b.{0,30}\b(otp|code)\b|\b(otp|code)\b.{0,30}\b(share|bata|batao|bata do|send|bhej|forward)",
            r"(OTP|ओटीपी|कोड).{0,30}(बता|शेयर|भेज)")),
    Flag("asks_pin", "Asks for your UPI PIN to receive money",
         _p(r"(enter|daal|daaliye|daalo|type)\b.{0,15}\b(upi )?pin\b|\bpin\b.{0,20}\b(receive|accept|paane|daal|daalo|dalke|daal do)",
            r"(पिन|PIN).{0,15}(डाल|दर्ज)")),
    Flag("urgency", "Creates urgency or threats",
         _p(r"\b(blocked|block|suspend|suspended|deactivated|disconnected|freeze|immediately|urgent|turant|abhi|tonight|aaj raat|"
            r"within \d+ ?hrs?|in \d+ ?(hours|hrs|min)|band ho|kat jayega|final notice|expire|arrested|arrest)\b",
            r"बंद हो जाएगा|ब्लॉक|तुरंत|काट दी जाएगी|गिरफ्तार|वरना")),
    Flag("money_bait", "Promises prizes, cashback or easy money",
         _p(r"\b(won|win|winner|lottery|lucky draw|prize|jeeta|cashback|guaranteed|double your money|"
            r"earn .{0,15}(day|daily)|roz|daily income|per task|300%|profit)\b",
            r"लॉटरी|इनाम|जीत|कैशबैक|रोज़ .{0,10}कमाएं|मुनाफा|लकी ड्रॉ")),
    Flag("upfront_fee", "Asks you to pay a fee first",
         _p(r"\b(processing fee|file charge|joining fee|registration fee|customs duty|redelivery fee|gst|"
            r"pay .{0,20}(fee|charge)|invest karna|pehle .{0,20}(invest|pay|bhar))\b",
            r"शुल्क|फीस|कस्टम ड्यूटी")),
    Flag("authority", "Impersonates police / govt / regulator",
         _p(r"\b(cbi|police|trai|cyber ?crime|customs|money laundering|illegal|income tax officer|ed notice)\b",
            r"पुलिस|सीबीआई|साइबर क्राइम|मनी लॉन्ड्रिंग|अवैध")),
    Flag("personal_info", "Asks for bank / Aadhaar / PAN details",
         _p(r"\b(bank details|card details|aadhaar|pan\b|card number|cvv|expiry date|re-?verify|verify your identity|kyc)\b",
            r"आधार|पैन|केवाईसी|बैंक विवरण")),
    Flag("call_number", "Pushes you to call / WhatsApp an unknown number",
         _p(r"\b(call|whatsapp|contact|press \d)\b.{0,20}(\+?91)?[6-9]\d{9}|press \d")),
    Flag("qr_to_receive", "Says to scan a QR code to *receive* money (scanning always sends money)",
         _p(r"\b(scan)\b.{0,25}\bqr\b.{0,50}\b(receive|get|paane|milenge|refund|cashback|credit)|"
            r"\bqr\b.{0,30}\bscan\b.{0,40}\b(receive|paane|milenge|pin)",
            r"QR.{0,20}स्कैन.{0,40}(पाने|पिन|मिलेंगे)")),
    Flag("new_number", "Claims to be someone you know on a new number and asks for money",
         _p(r"\b(new number|naya number|number (has )?changed|old number .{0,15}not working|lost my phone|"
            r"phone (kho|kharab|toot|chori))\b.{0,150}\b(send|bhej|bhejo|transfer|pay|upi|gift ?cards?|wapas)\b",
            r"नया नंबर.{0,120}(भेज|पैसे)")),
    Flag("remote_app", "Asks you to install a screen-sharing app (AnyDesk, TeamViewer ...)",
         _p(r"\b(any ?desk|team ?viewer|quick ?support|rust ?desk|screen ?share|share (the |your )?screen)\b")),
    Flag("apk_file", "Sends an app file (.apk) to install outside the Play Store",
         _p(r"\.apk\b|\bapk (file|bheji|download)|allow (all |sms )?(permissions?|access)|sabhi permission",
            r"\.apk")),
    Flag("never_share", "Includes a standard 'never share OTP' safety line",
         _p(r"\b(do not|don't|never) (share|asks?)\b", r"साझा न करें|शेयर न करें"), safe=True),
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
