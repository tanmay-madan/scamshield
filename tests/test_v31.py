"""Tests for v3.1: new scam families, their red flags and cleaner explanations."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from scamshield import redflags  # noqa: E402
from scamshield.api import get_model  # noqa: E402
from scamshield.model import CATEGORY_NAMES, FILLER  # noqa: E402


@pytest.mark.parametrize("text,key", [
    ("Hi mom, I lost my phone. This is my new number. Please send 8000 on GPay", "new_number"),
    ("Papa ye mera naya number hai, jaldi 5000 bhej do", "new_number"),
    ("Install AnyDesk and tell us the code to get your refund", "remote_app"),
    ("Please share your screen so our executive can help", "remote_app"),
    ("You are invited to our wedding, open Invitation.apk", "apk_file"),
    ("Install the app and allow SMS access to verify", "apk_file"),
])
def test_new_flags(text, key):
    assert key in {h["key"] for h in redflags.detect(text)}


@pytest.mark.parametrize("text", [
    "Hi, this is Ankit. I changed my number, please save this one",
    "Download the Amazon app for faster checkout",
    "Our support team will call you on your registered number",
])
def test_new_flags_ignore_everyday_messages(text):
    keys = {h["key"] for h in redflags.detect(text)}
    assert not keys & {"new_number", "remote_app", "apk_file"}


@pytest.mark.parametrize("text,verdicts", [
    ("Hi mom, I lost my phone. This is my new number. Please send 8000 on GPay urgently", {"scam", "suspicious"}),
    ("Wedding invitation from Rohit and Simran, please open Invitation.apk", {"scam", "suspicious"}),
    ("Your traffic challan of Rs 2,000 is unpaid. Pay now to avoid court: echallan-pay.online/dl", {"scam", "suspicious"}),
    ("Flipkart support: install AnyDesk and tell us the code to process your refund", {"scam", "suspicious"}),
    ("Hey it's Karan, new number. Save it. Catch up this weekend?", {"safe"}),
    ("FASTag: Rs 500 recharge successful. Balance Rs 812.", {"safe"}),
])
def test_new_scam_types_and_lookalikes(text, verdicts):
    assert get_model().analyze(text)["verdict"] in verdicts


def test_every_category_has_a_name():
    model = get_model()
    assert set(model.cat.classes_) <= set(CATEGORY_NAMES)


def test_explanations_skip_filler_and_internal_tokens():
    r = get_model().analyze("Aapko Rs 2,499 cashback mila hai. Receive karne ke liye UPI PIN daaliye")
    terms = [w["term"] for w in r["top_words"]]
    assert terms, "expected some explaining words"
    assert not any(t in FILLER for t in terms)
    assert not any("token" in t.lower() for t in terms)
