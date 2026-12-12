import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scamshield import entities, links, redflags  # noqa: E402
from scamshield.model import ScamShield  # noqa: E402

MODEL = Path(__file__).resolve().parents[1] / "models" / "scamshield.joblib"


# ---------------------------------------------------------------- red flags
@pytest.mark.parametrize("text,key", [
    ("Please share the OTP you received", "asks_otp"),
    ("code aaya hoga, jaldi bhej do", "asks_otp"),
    ("Enter UPI PIN to receive the money", "asks_pin"),
    ("PIN daal do aur paise receive karo", "asks_pin"),
    ("Your account will be blocked today", "urgency"),
    ("Pay processing fee to claim prize", "upfront_fee"),
    ("CBI officer will call you", "authority"),
    ("visit bit.ly/abc123 now", "shady_link"),
])
def test_flag_detected(text, key):
    assert key in {f["key"] for f in redflags.detect(text)}


def test_never_share_cancels_otp_flag():
    hits = redflags.detect("123456 is your OTP. Do not share it with anyone")
    assert any(h["key"] == "never_share" and h["safe"] for h in hits)
    assert not any(h["key"] == "asks_otp" for h in hits)


def test_vector_length():
    assert len(redflags.vector("hello")) == len(redflags.FLAG_KEYS)


# ---------------------------------------------------------------- links
@pytest.mark.parametrize("url,level", [
    ("sbi-kyc-update.xyz", "high"),
    ("http://paytrn-refund.in", "high"),     # rn -> m look-alike
    ("amaz0n-gift.top", "high"),             # 0 -> o look-alike
    ("hdfc.secure-verify.co.in/kyc", "high"),
    ("bit.ly/3xYz", "medium"),
    ("https://www.onlinesbi.sbi/login", "low"),
    ("https://amazon.in/orders", "low"),
])
def test_link_levels(url, level):
    assert links.analyze_url(url).level == level


def test_official_domain_marked():
    assert links.analyze_url("https://www.irctc.co.in").official


def test_find_urls():
    assert links.find_urls("go to sbi-kyc.xyz/login now, or www.example.com.") == ["sbi-kyc.xyz/login", "www.example.com"]


# ---------------------------------------------------------------- entities
def test_entities():
    e = entities.extract("Pay Rs 2,499 to rahul12@ybl or call +91 98765 43210, 2 lakh prize")
    assert e["upi_ids"] == ["rahul12@ybl"]
    assert e["phones"] == ["+919876543210"]
    assert "Rs 2,499" in e["amounts"] and "2 lakh" in e["amounts"]
    assert e["emails"] == []


# ---------------------------------------------------------------- model
@pytest.fixture(scope="module")
def model():
    if not MODEL.exists():
        pytest.skip("model not trained - run: python -m scamshield.train")
    return ScamShield.load(MODEL)


@pytest.mark.parametrize("text", [
    "Dear customer your HDFC account will be blocked. Update KYC at hdfc-kyc.top",
    "Aapke naam pe illegal parcel pakda gaya hai, cyber crime officer se baat kare",
    "Earn 2000 daily by liking videos, joining fee 299 only",
])
def test_scams_flagged(model, text):
    assert model.analyze(text)["verdict"] == "scam"


@pytest.mark.parametrize("text", [
    "Bhai kal milte hai college ke bahar",
    "Rs 250 debited from A/c XX1111 to Zomato. Not you? Call the number on your card",
    "Meeting moved to 3 pm, same link",
])
def test_safe_not_flagged(model, text):
    assert model.analyze(text)["verdict"] == "safe"


def test_dangerous_link_raises_score(model):
    calm = "Please check the details at secure-update-sbi.xyz"
    assert model.analyze(calm)["verdict"] in {"scam", "suspicious"}


def test_analyze_shape(model):
    r = model.analyze("Your SBI account is blocked, click sbi.xyz")
    assert {"scam_probability", "verdict", "risk_score", "category", "red_flags", "links", "entities"} <= set(r)
    assert 0 <= r["scam_probability"] <= 1
