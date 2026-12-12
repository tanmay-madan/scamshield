<div align="center">

# 🛡️ ScamShield

**Paste an SMS or WhatsApp message and find out if it's a scam, with every warning sign marked.**
Built for Indian scams (fake KYC, UPI "refunds", task jobs, digital arrest…) in English and Hinglish.

![CI](https://github.com/tanmay-madan/scamshield/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)
![scikit-learn](https://img.shields.io/badge/ML-scikit--learn-f7931e)
![Docker](https://img.shields.io/badge/deploy-Docker-2496ed)

<img src="docs/hero.png" width="860" alt="ScamShield home page">

</div>

## What it does

| | |
|---|---|
| <img src="docs/verdict.png" width="400"> | **Check a message**: get a verdict (scam / check carefully / safe), a 0–100 risk score and the scam type. The message is marked up in place: red for warning signs, amber for words the model links to scams. A stamp shows the verdict.<br><br>**Links inside the message** are checked for look-alike domains (`paytrn` → paytm, `amaz0n` → amazon), cheap domain endings, shorteners and fake sub-domains.<br><br>**Extracted details**: phone numbers, UPI IDs and amounts the scammer wants you to use.<br><br>**What to do**: specific advice for each scam type, plus the 1930 helpline. |
| <img src="docs/mobile.png" width="260"> | **Upload a screenshot**: OCR (Tesseract) reads WhatsApp/SMS screenshots, including dark mode, and analyzes the text.<br><br>**Works on mobile**, with keyboard access and reduced-motion support.<br><br>**Feedback loop**: "Was this right?" saves corrections to `data/feedback.jsonl` for the next training round. |

<table><tr>
<td width="50%"><b>Check a link</b><br><img src="docs/link.png"></td>
<td width="50%"><b>Check many</b>: upload a CSV of up to 500 messages, get a summary and download the results<br><img src="docs/batch.png"></td>
</tr></table>

## How it works

```
                    ┌────────────────────────────┐
 message ─────────► │ 11 readable red-flag rules │ ── "asks for OTP", "PIN to receive money", "fee first", …
   │                └────────────────────────────┘
   │                ┌────────────────────────────┐
   ├──────────────► │ word TF-IDF (1–2 grams)    │
   │                │ char TF-IDF (2–5 grams)    │ ──► logistic regression ──► scam probability
   │                └────────────────────────────┘          │                + per-word explanation
   │                                                         └──► 2nd classifier ──► scam type (11 classes)
   │                ┌────────────────────────────┐
   └──────────────► │ link analyzer              │ ──► risk 0–100 ──┐
                    └────────────────────────────┘                  ▼
                                                     fusion: a dangerous link raises the final score
```

- **Char n-grams** handle Hinglish spellings and tricks like `K.Y.C` or `@ccount`.
- **Logistic regression** was chosen after a head-to-head comparison (below): most accurate, best calibrated, and every word's effect can be shown to the user.
- **Fusion**: a message with calm wording but a typo-squatted link still gets flagged.

## Results

All numbers come from data the model **never saw in training**. For the Indian set, whole *templates* are held out, so the model can't score well by memorising phrasings. Each result is averaged over 5 different hold-outs.

| Model | Accuracy (new Indian phrasings) | F1 | F1 (real SMS) | Brier ↓ | Latency |
|---|---|---|---|---|---|
| **Logistic regression** (in use) | **95.6% ± 5.2** | **0.951** | **0.962** | **0.038** | 0.17 ms |
| Linear SVM (calibrated) | 90.6% ± 4.9 | 0.891 | 0.936 | 0.067 | 0.18 ms |
| Naive Bayes | 90.5% ± 5.5 | 0.909 | 0.895 | 0.083 | 0.18 ms |

Also: **99.0%** accuracy on 1,115 real SMS (SMS Spam Collection test split) and **~70%** accuracy on the exact scam type. Full report: [`reports/metrics.json`](reports/metrics.json). The app's **How it works** tab shows the confusion matrix and the most influential words.

<img src="docs/model.png" width="700" alt="Model page">

### Limitations
- The Indian data is **synthetic** (generated from 116 templates, since there's no public labelled Indian scam dataset). Real-world accuracy will be lower.
- The hand-written test set is small (30 messages) and some rules were refined after looking at its errors, so its 100% is optimistic.
- Scam-type prediction is weak for some types (task jobs, loan apps) when their template is held out.

## API

Interactive docs at `/docs` (Swagger).

| Method | Endpoint | Does |
|---|---|---|
| `POST` | `/api/analyze` | `{"text": "..."}` → verdict, risk, type, red flags, links, entities, explanation |
| `POST` | `/api/batch` | `{"texts": [...]}` → up to 500 at once, with summary |
| `POST` | `/api/batch/csv` | CSV upload, one message per row |
| `POST` | `/api/link` | `{"url": "..."}` → link risk and reasons |
| `POST` | `/api/ocr` | image upload → extracted text + analysis |
| `GET` | `/api/insights` | evaluation report used by the UI |
| `POST` | `/api/feedback` | store a correction for retraining |
| `GET` | `/health` | status, model version, OCR availability |

```bash
curl -X POST localhost:8000/api/analyze -H "content-type: application/json" \
  -d '{"text": "Aapko Rs 2,499 cashback mila hai. Receive karne ke liye UPI PIN daaliye"}'
```

## Run it

```bash
make install     # pip install -r requirements-dev.txt
make train       # build data, compare 3 models, write reports/
make run         # http://localhost:8000
make test        # 37 tests (rules, links, entities, model, API)
```
Or with Docker (includes OCR): `make docker` → http://localhost:7860

**Deploy free:** create a Docker Space on Hugging Face and push this repo. The Dockerfile already uses port 7860.

## Project structure

```
src/scamshield/
  redflags.py     readable rule-based warning signs
  links.py        URL risk: typo-squatting, look-alike characters, shady endings
  entities.py     phones, UPI IDs, amounts, links, emails
  model.py        ScamShield model, fusion and explanations
  train.py        training, 3-model comparison, reports
  api.py          FastAPI app (REST + serves the web UI)
web/index.html    single-page UI (no framework, self-hosted fonts)
data/             SMS corpus, Indian/Hinglish generator, hand-written test set
tests/            pytest suite
```

## Roadmap
- [ ] Fine-tune MuRIL / IndicBERT and compare with this baseline
- [ ] Retrain on real reported messages collected through feedback
- [ ] Hindi (Devanagari) support for text and OCR
- [ ] WhatsApp / Telegram bot: forward a message, get a verdict

---
Educational project. If you've lost money, call **1930** or report at **cybercrime.gov.in**.
