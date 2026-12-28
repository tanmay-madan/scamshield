"""Tests for v3: real data labels, promo verdict, Hindi, UPI QR check, fraud report."""
import io
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "data"))

import qrcode  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from label_real import relabel  # noqa: E402
from scamshield import api, qr, redflags  # noqa: E402
from scamshield.report import build_report  # noqa: E402
from scamshield.train import near_duplicate_key, split_real  # noqa: E402

needs_model = pytest.mark.skipif(not api.MODEL_PATH.exists(), reason="model not trained")
client = TestClient(api.app)


def qr_png(payload: str) -> bytes:
    buf = io.BytesIO()
    qrcode.make(payload).save(buf, "PNG")
    return buf.getvalue()


# ---------------------------------------------------------------- real data labels
@pytest.mark.parametrize("text,source,expected", [
    ("Get 50% off at shoppersstop.com bit.ly/x", "spam", "promo"),
    ("<#> 1347 is your OTP to login. Do not share with anyone.", "spam", "safe"),
    ("Do not click on unknown links offering cashback, attractive returns. -RBI", "spam", "safe"),
    ("Online part-time job, earn 1000-3000 rs every day, contact wa.me/919999999999", "spam", "scam"),
    ("Add my assistant Rama's WhatsApp, and she will notify you of the stock name", "ham", "scam"),
    ("The market closed flat all day today", "ham", None),  # scam-group chatter: left out
    ("Ok, see you at 7", "ham", "safe"),
    ("5GB ???? ????? ??????", "spam", None),  # broken encoding: left out
])
def test_relabel(text, source, expected):
    assert relabel(text, source)[0] == expected


def test_near_duplicates_share_a_key():
    a = "FREE 2GB data is yours! Claim on Airtel Thanks App i.airtel.in/2GB_FR"
    b = "FREE 2GB data is yours! Claim on Airtel Thanks App i.airtel.in/2gb_rc14"
    assert near_duplicate_key(a) == near_duplicate_key(b)


def test_real_split_has_no_near_duplicate_leak():
    import pandas as pd

    df = pd.read_csv(ROOT / "data" / "real" / "india_real_labeled.csv").dropna(subset=["label"])
    tr, te = split_real(df)
    assert len(te) > 0.3 * len(df)
    assert not set(tr["text"].map(near_duplicate_key)) & set(te["text"].map(near_duplicate_key))


# ---------------------------------------------------------------- Hindi + QR red flags
@pytest.mark.parametrize("text,key", [
    ("प्रिय ग्राहक, आपका खाता आज बंद हो जाएगा", "urgency"),
    ("सर, गलती से OTP चला गया है, कृपया वो OTP बता दीजिए", "asks_otp"),
    ("आपने लॉटरी में 25 लाख जीते हैं", "money_bait"),
    ("मैं साइबर क्राइम से बोल रहा हूं", "authority"),
    ("Scan this QR to receive Rs 5000 cashback", "qr_to_receive"),
])
def test_new_flags(text, key):
    assert key in {h["key"] for h in redflags.detect(text)}


def test_hindi_never_share_is_reassuring():
    keys = {h["key"] for h in redflags.detect("आपका OTP 4821 है। किसी के साथ साझा न करें")}
    assert "never_share" in keys and "asks_otp" not in keys


# ---------------------------------------------------------------- verdicts
@needs_model
@pytest.mark.parametrize("text,verdicts", [
    ("Flat 40% off on Lenskart eyeglasses this weekend! Shop now lenskart.com", {"promo"}),
    ("Recharge with Rs 299 and get 1.5GB/day, unlimited calls for 28 days. i.airtel.in/recharge", {"promo"}),
    ("प्रिय ग्राहक, आपका SBI खाता आज बंद हो जाएगा। तुरंत KYC अपडेट करें sbi-kyc.xyz", {"scam"}),
    ("मम्मी, मैं शाम 7 बजे तक घर पहुंच जाऊंगा", {"safe"}),
])
def test_verdicts(text, verdicts):
    assert api.get_model().analyze(text)["verdict"] in verdicts


@needs_model
def test_probabilities_sum_to_one():
    p = api.get_model().analyze("Lunch at 1?")["probabilities"]
    assert set(p) == {"safe", "promo", "scam"} and abs(sum(p.values()) - 1) < 1e-3


# ---------------------------------------------------------------- UPI QR
def test_parse_upi():
    u = qr.parse_upi("upi://pay?pa=shop@okaxis&pn=Sharma%20Store&am=250.50&cu=INR&mc=5411")
    assert u["payee_vpa"] == "shop@okaxis" and u["payee_name"] == "Sharma Store"
    assert u["amount"] == 250.5 and u["merchant_code"] == "5411"
    assert qr.parse_upi("https://example.com") is None


def test_refund_qr_is_scam():
    r = qr.check_image(qr_png("upi://pay?pa=refund.desk9821@ybl&pn=Paytm%20Refund&am=4999&tn=Receive%20cashback"))
    res = r["results"][0]
    assert r["verdict"] == "scam"
    assert {"receive_lure", "impersonation", "preset_amount"} <= {f["key"] for f in res["flags"]}
    assert "SENDS ₹4,999" in res["meaning"]


def test_shop_qr_is_safe():
    r = qr.check_image(qr_png("upi://pay?pa=sharmagrocery@okaxis&pn=Sharma%20General%20Store&mc=5411"))
    assert r["verdict"] == "safe"


def test_person_qr_with_big_amount_is_suspicious():
    r = qr.check_image(qr_png("upi://pay?pa=9876543210@paytm&pn=Rahul&am=15000"))
    assert r["verdict"] == "suspicious"


def test_link_qr_uses_link_checker():
    r = qr.check_image(qr_png("https://sbi-kyc-update.xyz/login"))
    assert r["results"][0]["kind"] == "link" and r["verdict"] == "scam"


def test_qr_errors():
    with pytest.raises(qr.QRError):
        qr.check_image(b"not an image")
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (120, 120), "white").save(buf, "PNG")
    with pytest.raises(qr.QRError, match="No QR code"):
        qr.check_image(buf.getvalue())


@needs_model
def test_qr_api():
    r = client.post("/api/qr", files={"file": ("qr.png", qr_png("upi://pay?pa=x1@ybl&pn=Lottery%20Prize"), "image/png")})
    assert r.status_code == 200 and r.json()["verdict"] == "scam"
    bad = client.post("/api/qr", files={"file": ("a.txt", b"hello", "text/plain")})
    assert bad.status_code == 422


# ---------------------------------------------------------------- fraud report
def test_build_report_fields():
    analysis = {
        "text": "Your SBI account is blocked. Call 9876543210 or visit sbi-kyc.xyz",
        "category": "kyc_bank", "category_name": "Fake KYC / bank block",
        "red_flags": [{"label": "Creates urgency or threats", "safe": False},
                      {"label": "Includes a standard 'never share OTP' safety line", "safe": True}],
        "entities": {"phones": ["9876543210"], "upi_ids": []},
        "links": [{"url": "sbi-kyc.xyz"}],
    }
    rep = build_report(analysis, sender="VM-SBIALRT", received="24-12-2026 10:15")
    assert "VM-SBIALRT" in rep["text"] and "9876543210" in rep["text"] and "sbi-kyc.xyz" in rep["text"]
    assert "never share" not in rep["text"]  # reassuring flags aren't listed as reasons
    assert rep["fields"]["category"].startswith("KYC expiry")
    assert rep["where"]["lost_money"]["url"] == "https://cybercrime.gov.in"


@needs_model
def test_report_api_and_analyze_include_report():
    text = "Your SBI account will be blocked today. Update KYC now: sbi-kyc.xyz"
    assert "report" in client.post("/api/analyze", json={"text": text}).json()
    r = client.post("/api/report", json={"text": text, "sender": "AD-SBIBNK", "medium": "SMS"})
    assert r.status_code == 200 and "AD-SBIBNK" in r.json()["text"]
    assert "report" not in client.post("/api/analyze", json={"text": "Lunch at 1?"}).json()


@pytest.mark.parametrize("payload", [
    "upi://pay?pa=Q629384710@ybl&pn=Raju%20Tea%20Stall&mc=0000",                      # PhonePe shop sticker
    "upi://pay?pa=paytmqr281005050101abcd@paytm&pn=Sharma%20Store&mc=5411",           # Paytm soundbox
    "upi://pay?pa=bistro.cafe@okbizaxis&pn=Bistro%20Cafe&mc=5812&am=1240&tn=Bill",    # shop bill with amount
    "upi://pay?pa=neha.s@oksbi&pn=Neha%20Sharma&am=450&tn=Dinner",                    # friend splitting a bill
    "upi://pay?pa=aman.v@axisb&pn=Aman%20Verma",                                       # less common bank handle
])
def test_everyday_qr_codes_are_not_flagged(payload):
    assert qr.check_payload(payload)["verdict"] == "safe"


def test_shop_qr_is_not_called_a_person():
    r = qr.check_payload("upi://pay?pa=Q629384710@ybl&pn=Raju%20Tea%20Stall&mc=0000")
    assert "number_vpa" not in {f["key"] for f in r["flags"]}


def test_malformed_handle_is_suspicious():
    assert qr.check_payload("upi://pay?pa=rahul@12-x&pn=Rahul")["verdict"] == "suspicious"
