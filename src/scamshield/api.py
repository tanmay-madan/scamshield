"""ScamShield REST API + web app.

Run:  uvicorn scamshield.api:app --reload --app-dir src
Docs: http://localhost:8000/docs
"""
from __future__ import annotations

import csv
import io
import json
import logging
import shutil
import time
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import links, qr
from .model import ScamShield
from .report import build_report

ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = ROOT / "models" / "scamshield.joblib"
INSIGHTS = ROOT / "reports" / "insights.json"
FEEDBACK = ROOT / "data" / "feedback.jsonl"
WEB = ROOT / "web" / "index.html"

MAX_CHARS = 2000
MAX_BATCH = 500

log = logging.getLogger("scamshield")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

app = FastAPI(
    title="ScamShield API",
    version=ScamShield.version,
    description="Detects Indian SMS / WhatsApp / UPI scams in English, Hinglish and Hindi, checks UPI QR codes, "
                "and explains why.",
)
app.mount("/static", StaticFiles(directory=ROOT / "web"), name="static")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@lru_cache(maxsize=1)
def get_model() -> ScamShield:
    if not MODEL_PATH.exists():
        log.info("No model found - training one (first run, ~5s)")
        from .train import train_and_save
        return train_and_save()
    return ScamShield.load(MODEL_PATH)


# ------------------------------------------------------------------ schemas
class AnalyzeIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_CHARS, examples=["Your SBI account is blocked. Update KYC: sbi-kyc.xyz"])


class BatchIn(BaseModel):
    texts: list[str] = Field(..., min_length=1, max_length=MAX_BATCH)


class LinkIn(BaseModel):
    url: str = Field(..., min_length=3, max_length=500)


class FeedbackIn(BaseModel):
    text: str = Field(..., max_length=MAX_CHARS)
    predicted: str
    correct_label: str = Field(..., pattern="^(scam|promo|safe)$")


class ReportIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_CHARS)
    sender: str = Field("", max_length=60, description="Number or SMS header it came from")
    received: str = Field("", max_length=40, description="Date and time you got it")
    medium: str = Field("SMS", pattern="^(SMS|WhatsApp|Call)$")


# ------------------------------------------------------------------ helpers
def _analyze(text: str) -> dict:
    t0 = time.perf_counter()
    r = get_model().analyze(text.strip())
    r["latency_ms"] = round((time.perf_counter() - t0) * 1000, 2)
    if r["verdict"] in ("scam", "suspicious"):
        r["report"] = build_report(r)
    return r


def _batch(texts: list[str]) -> dict:
    model = get_model()
    rows = []
    for t in texts:
        t = (t or "").strip()[:MAX_CHARS]
        if not t:
            continue
        r = model.analyze(t)
        rows.append({"text": t, "verdict": r["verdict"], "risk_score": r["risk_score"],
                     "category_name": r["category_name"], "flags": [f["label"] for f in r["red_flags"] if not f["safe"]]})
    summary = {v: sum(1 for r in rows if r["verdict"] == v) for v in ("scam", "suspicious", "promo", "safe")}
    cats: dict[str, int] = {}
    for r in rows:
        if r["category_name"]:
            cats[r["category_name"]] = cats.get(r["category_name"], 0) + 1
    return {"total": len(rows), "summary": summary, "categories": cats, "results": rows}


# ------------------------------------------------------------------ routes
@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB)


@app.get("/health")
def health():
    m = get_model()
    return {"status": "ok", "model": m.kind, "version": m.version, "ocr": shutil.which("tesseract") is not None}


@app.post("/api/analyze")
def analyze(body: AnalyzeIn):
    return _analyze(body.text)


@app.post("/api/batch")
def batch(body: BatchIn):
    return _batch(body.texts)


@app.post("/api/batch/csv")
async def batch_csv(file: UploadFile = File(...)):
    raw = (await file.read()).decode("utf-8", errors="ignore")
    reader = csv.reader(io.StringIO(raw))
    rows = [r for r in reader if r]
    if rows and rows[0] and rows[0][0].strip().lower() in {"text", "message", "sms"}:
        rows = rows[1:]
    texts = [r[0] for r in rows][:MAX_BATCH]
    if not texts:
        raise HTTPException(400, "CSV is empty - put one message per row in the first column")
    return _batch(texts)


@app.post("/api/link")
def link(body: LinkIn):
    return links.analyze_url(body.url).to_dict()


@app.post("/api/ocr")
async def ocr(file: UploadFile = File(...)):
    """Read text from a screenshot (WhatsApp / SMS) and analyze it."""
    if not shutil.which("tesseract"):
        raise HTTPException(503, "OCR is not installed on this server")
    import pytesseract
    from PIL import Image, ImageOps

    data = await file.read()
    if len(data) > 8_000_000:
        raise HTTPException(413, "Image too large (max 8 MB)")
    try:
        img = Image.open(io.BytesIO(data))
    except Exception:
        raise HTTPException(400, "Not a valid image")
    gray = ImageOps.grayscale(img)
    if gray.width < 1200:  # upscale small screenshots for better OCR
        gray = gray.resize((gray.width * 2, gray.height * 2))
    if sum(gray.resize((50, 50)).getdata()) / 2500 < 110:  # dark-mode screenshot -> invert
        gray = ImageOps.invert(gray)
    langs = "eng+hin" if "hin" in pytesseract.get_languages(config="") else "eng"
    text = pytesseract.image_to_string(gray, lang=langs).strip()
    text = " ".join(line.strip() for line in text.splitlines() if line.strip())
    if not text:
        raise HTTPException(422, "Couldn't read any text from this image")
    return {"extracted_text": text[:MAX_CHARS], "analysis": _analyze(text[:MAX_CHARS])}


@app.post("/api/qr")
async def qr_check(file: UploadFile = File(...)):
    """Decode a QR code image and explain what scanning it would really do (nothing is paid)."""
    data = await file.read()
    try:
        return qr.check_image(data, get_model())
    except qr.QRError as exc:
        raise HTTPException(422, str(exc))


@app.post("/api/report")
def report(body: ReportIn):
    """Ready-to-paste text for Chakshu (sancharsaathi.gov.in) or cybercrime.gov.in."""
    r = _analyze(body.text)
    return build_report(r, sender=body.sender.strip(), received=body.received.strip(), medium=body.medium)


@app.get("/api/insights")
def insights():
    if not INSIGHTS.exists():
        raise HTTPException(404, "Run training first: python -m scamshield.train")
    return json.loads(INSIGHTS.read_text())


@app.post("/api/feedback")
def feedback(body: FeedbackIn):
    """Store user corrections; they become training data for the next model."""
    FEEDBACK.parent.mkdir(parents=True, exist_ok=True)
    with FEEDBACK.open("a", encoding="utf-8") as f:
        f.write(json.dumps({**body.model_dump(), "at": datetime.now(timezone.utc).isoformat()}, ensure_ascii=False) + "\n")
    return {"ok": True}
