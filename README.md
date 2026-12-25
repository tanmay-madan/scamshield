<div align="center">

# 🛡️ ScamShield

**Paste an SMS or WhatsApp message and find out if it's a scam, with every warning sign marked.**
Built for Indian scams (fake KYC, UPI "refunds", task jobs, digital arrest…) in English, Hinglish and Hindi.
Tested on **real Indian SMS**, tells scams apart from ordinary adverts, checks **UPI QR codes**, and writes the fraud report for you.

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
<td width="50%"><b>Check a UPI QR code</b>: scanning a QR and entering your PIN always <i>sends</i> money. Upload a QR "for a refund" and see exactly who it pays and why it's a trap<br><img src="docs/qr.png"></td>
<td width="50%"><b>Report it</b>: a ready-to-paste complaint for <a href="https://sancharsaathi.gov.in/sfc/">Chakshu</a> (no money lost) or 1930 / cybercrime.gov.in (money lost), with the sender, numbers and links filled in<br><img src="docs/report.png"></td>
</tr></table>

**Three verdicts**: *Scam*, *Advert* or *Looks safe* (plus *Check carefully* in between). Airtel and Flipkart offers are adverts, not scams, and the app says so.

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
   │                │ char TF-IDF (2–5 grams)    │ ──► logistic regression ──► safe / advert / scam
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

All numbers come from data the model **never saw in training**.

### On real Indian messages

1,594 real SMS from Indian phones ([Indian Telecom SMS Spam Collection](https://github.com/junioralive/india-spam-sms-classification), MIT licence): bank alerts, OTPs, Airtel / Vi / shopping adverts, chats, and job and stock-tip scams. The source only had *ham / spam*, which doesn't match "is this a scam?", so [`data/label_real.py`](data/label_real.py) relabels it with rules I checked by reading the messages. Every change keeps its reason in [`india_real_labeled.csv`](data/real/india_real_labeled.csv). Along the way it found hundreds of "ham" rows that are really messages from a WhatsApp **stock-tip scam group**. 667 messages are held out, and near-identical ones (the same Airtel offer with a different link) never sit on both sides.

| | Result |
|---|---|
| Accuracy (scam / advert / safe) | **98.5%** |
| Real adverts wrongly called scams, old two-label model | **98.6%** |
| Real adverts wrongly called scams, v3 with an "advert" label | **0%** |
| Accuracy without the real data in training | 74.4% (so the real data matters) |

Real scams are rare in this set (23), so scam recall on real messages is the weak spot (it caught 4 of 8). More real reported scams are the next fix.

### On new scam phrasings

For the synthetic Indian set, whole *templates* are held out, so the model can't score well by memorising phrasings. Averaged over 5 different hold-outs:

| Model | Accuracy (new Indian phrasings) | F1 | Real Indian (accuracy) | Brier ↓ | Latency |
|---|---|---|---|---|---|
| **Logistic regression** (in use) | **96.2% ± 2.9** | **0.953** | **98.5%** | **0.030** | 0.17 ms |
| Linear SVM (calibrated) | 92.6% ± 1.9 | 0.906 | 97.8% | 0.051 | 0.20 ms |
| Naive Bayes | 86.7% ± 3.2 | 0.865 | 93.4% | 0.122 | 0.20 ms |

Also: **99.6%** accuracy on 1,115 real UK SMS (SMS Spam Collection test split) and **~66%** accuracy on the exact scam type. Full report: [`reports/metrics.json`](reports/metrics.json). The app's **How it works** tab shows the confusion matrix and the most influential words.

<img src="docs/model.png" width="700" alt="Model page">

### Limitations
- Few real Indian **scams** are publicly available, so scam examples are still mostly synthetic (138 templates in English, Hinglish and Hindi). Scam recall on real messages is lower than the synthetic numbers suggest.
- The real-data labels come from rules plus my own reading, not from several independent annotators.
- The hand-written test set is small (30 messages) and some rules were refined after looking at its errors, so its 96.7% is optimistic.
- The QR check reads only what is inside the code. It can't tell whether a person's UPI ID belongs to who they claim to be.
- Scam-type prediction is weak for some types (task jobs, loan apps) when their template is held out.

## API

Interactive docs at `/docs` (Swagger).

| Method | Endpoint | Does |
|---|---|---|
| `POST` | `/api/analyze` | `{"text": "..."}` → verdict, risk, type, red flags, links, entities, explanation |
| `POST` | `/api/batch` | `{"texts": [...]}` → up to 500 at once, with summary |
| `POST` | `/api/batch/csv` | CSV upload, one message per row |
| `POST` | `/api/link` | `{"url": "..."}` → link risk and reasons |
| `POST` | `/api/qr` | QR image upload → who it pays, how much, warning signs |
| `POST` | `/api/report` | `{"text", "sender", "medium"}` → ready-to-paste fraud report |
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
make test        # 67 tests (rules, links, QR, reports, real-data labels, model, API)
```
Or with Docker (includes OCR): `make docker` → http://localhost:7860

**Deploy free:** create a Docker Space on Hugging Face and push this repo. The Dockerfile already uses port 7860.

## Project structure

```
src/scamshield/
  redflags.py     readable rule-based warning signs
  links.py        URL risk: typo-squatting, look-alike characters, shady endings
  qr.py           UPI QR decoding and scam check
  report.py       ready-to-paste reports for Chakshu / cybercrime.gov.in
  entities.py     phones, UPI IDs, amounts, links, emails
  model.py        ScamShield model, fusion and explanations
  train.py        training, 3-model comparison, reports
  api.py          FastAPI app (REST + serves the web UI)
web/index.html    single-page UI (no framework, self-hosted fonts)
data/             SMS corpora (UK + real Indian), relabelling script, Indian generator, hand-written test set
tests/            pytest suite
```

## Roadmap
- [ ] Fine-tune MuRIL / IndicBERT and compare with this baseline
- [ ] Retrain on real reported messages collected through feedback
- [x] Hindi (Devanagari) support for text and OCR
- [x] Test on real Indian SMS; separate adverts from scams
- [x] UPI QR-code check and ready-to-paste fraud reports
- [ ] WhatsApp / Telegram bot: forward a message, get a verdict

---
Educational project. If you've lost money, call **1930** or report at **cybercrime.gov.in**.
