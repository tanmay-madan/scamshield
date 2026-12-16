import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fastapi.testclient import TestClient  # noqa: E402

from scamshield import api  # noqa: E402

if not api.MODEL_PATH.exists():
    pytest.skip("model not trained - run: python -m scamshield.train", allow_module_level=True)

client = TestClient(api.app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_index_served():
    r = client.get("/")
    assert r.status_code == 200 and "ScamShield" in r.text


def test_analyze():
    r = client.post("/api/analyze", json={"text": "Your SBI account is blocked. Update KYC: sbi-kyc.xyz"})
    body = r.json()
    assert r.status_code == 200
    assert body["verdict"] == "scam" and body["links"] and body["latency_ms"] >= 0


def test_analyze_rejects_empty_and_huge():
    assert client.post("/api/analyze", json={"text": ""}).status_code == 422
    assert client.post("/api/analyze", json={"text": "a" * 5000}).status_code == 422


def test_batch():
    r = client.post("/api/batch", json={"texts": ["hi bro", "You won 25 lakh lottery, pay 999 fee now"]})
    body = r.json()
    assert body["total"] == 2 and body["summary"]["scam"] >= 1


def test_batch_csv():
    csv = "text\nhello there\nYour account will be blocked, update KYC at kyc-sbi.xyz\n"
    r = client.post("/api/batch/csv", files={"file": ("m.csv", csv, "text/csv")})
    assert r.status_code == 200 and r.json()["total"] == 2


def test_link():
    r = client.post("/api/link", json={"url": "paytrn-refund.in"})
    assert r.json()["level"] == "high"


def test_feedback(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "FEEDBACK", tmp_path / "fb.jsonl")
    r = client.post("/api/feedback", json={"text": "x", "predicted": "safe", "correct_label": "scam"})
    assert r.json() == {"ok": True} and (tmp_path / "fb.jsonl").exists()


def test_ocr_reads_dark_whatsapp_screenshot():
    import shutil
    if not shutil.which("tesseract"):
        pytest.skip("tesseract not installed")
    img = Path(__file__).parent / "fixtures" / "whatsapp_dark.png"
    r = client.post("/api/ocr", files={"file": ("s.png", img.read_bytes(), "image/png")})
    body = r.json()
    assert r.status_code == 200
    assert "hdfc-kyc-verify.top" in body["extracted_text"]
    assert body["analysis"]["verdict"] == "scam"
