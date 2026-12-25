<div align="center">

# ScamShield

### Scam detection for Indian SMS and WhatsApp messages

Paste a message, upload a screenshot or scan a UPI QR code.<br>
ScamShield tells you whether it's a **scam**, an **advert** or **safe**, and shows exactly why.

[![CI](https://github.com/tanmay-madan/scamshield/actions/workflows/ci.yml/badge.svg)](https://github.com/tanmay-madan/scamshield/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)
![scikit-learn](https://img.shields.io/badge/ML-scikit--learn-f7931e)
![Docker](https://img.shields.io/badge/deploy-Docker-2496ed)

<img src="docs/hero.png" width="860" alt="ScamShield home page">

[Features](#features) · [How it works](#how-it-works) · [Results](#results) · [API](#api) · [Run it](#run-it)

</div>

---

## Why

Fake KYC alerts, UPI "refunds", part-time task jobs and "digital arrest" threats reach Indian phones every day. Common spam datasets, such as the UK SMS Spam Collection, don't cover these scams, and they treat every promotional SMS as spam. ScamShield is built for Indian messages, including **English, Hinglish and Hindi**, and it separates real scams from ordinary adverts such as an Airtel recharge offer.

Every verdict comes with its evidence: the warning signs in the text, the risky links and the details a scammer wants you to use.

## Features

| | |
|---|---|
| <img src="docs/verdict.png" width="420" alt="Verdict with highlighted warning signs"> | **Message check.** A verdict (*Scam*, *Check carefully*, *Advert* or *Looks safe*), a 0–100 risk score and the scam type. Warning signs are highlighted in place: red for rule matches, amber for words the model links to scams.<br><br>**Link analysis.** Look-alike domains (`paytrn` → paytm, `amaz0n` → amazon), cheap domain endings, URL shorteners and fake sub-domains.<br><br>**Extracted details.** Phone numbers, UPI IDs and amounts in the message.<br><br>**Clear next steps.** Advice for each scam type, plus the 1930 helpline. |
| <img src="docs/mobile.png" width="260" alt="Mobile view"> | **Screenshot upload.** OCR reads WhatsApp and SMS screenshots in English and Hindi, including dark mode.<br><br>**Accessible.** Works on mobile, with keyboard navigation and reduced-motion support.<br><br>**Feedback loop.** "Was this right?" stores corrections for the next training round. |

<table>
<tr>
<td width="50%"><b>UPI QR check</b><br>Scanning a QR and entering your PIN always <i>sends</i> money. Upload a QR you were sent "for a refund" and see exactly who it pays and why it's a trap.<br><br><img src="docs/qr.png" alt="UPI QR check"></td>
<td width="50%"><b>Fraud report</b><br>A ready-to-paste complaint for <a href="https://sancharsaathi.gov.in/sfc/">Chakshu</a> (no money lost) or 1930 / cybercrime.gov.in (money lost), with the sender, numbers and links filled in.<br><br><img src="docs/report.png" alt="Fraud report"></td>
</tr>
<tr>
<td width="50%"><b>Link check</b><br>Check any URL on its own.<br><br><img src="docs/link.png" alt="Link check"></td>
<td width="50%"><b>Batch scan</b><br>Upload a CSV of up to 500 messages, get a summary and download the results.<br><br><img src="docs/batch.png" alt="Batch scan"></td>
</tr>
</table>

## How it works

```text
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

- **Character n-grams** handle Hinglish spellings and obfuscation such as `K.Y.C` or `@ccount`.
- **Logistic regression** was chosen over a linear SVM and Naive Bayes: it scored best, is the best calibrated, and lets the app show the effect of every word.
- **Score fusion** means a calmly worded message with a typo-squatted link is still flagged.

## Results

Every number below comes from data the model **never saw during training**. The full report is in [`reports/metrics.json`](reports/metrics.json).

### At a glance

| Evaluation | Result |
|---|---|
| Real Indian SMS, three-way accuracy (scam / advert / safe) | **98.5%** |
| Real adverts wrongly called scams | **0%** (a two-label model called 98.6% of them scams) |
| Real Indian **scams** caught | **4 of 8**, the main weakness (see [Limitations](#limitations)) |
| New Indian scam phrasings (whole templates held out, 5 splits) | **96.2% ± 2.9** accuracy, 0.953 F1 |
| Real UK SMS (SMS Spam Collection test split, 1,115 messages) | **99.6%** accuracy |

### Real Indian messages

The model is tested on 1,594 real SMS from Indian phones from the [Indian Telecom SMS Spam Collection](https://github.com/junioralive/india-spam-sms-classification) (MIT licence): bank alerts, OTPs, telecom and shopping adverts, personal chats, and job and stock-tip scams.

The source only labels messages *ham* or *spam*, which doesn't answer "is this a scam?". [`data/label_real.py`](data/label_real.py) relabels every message as safe, advert or scam, and records the reason for each change in [`india_real_labeled.csv`](data/real/india_real_labeled.csv). This surfaced hundreds of "ham" messages that actually came from a WhatsApp stock-tip scam group.

667 messages are held out for testing, and near-duplicates (such as the same offer with a different link) never appear on both sides of the split. Without this real data in training, accuracy drops to 74.4%.

### Model comparison

On the synthetic Indian set, whole *templates* are held out, so a model can't score well by memorising phrasings. The numbers are averaged over 5 different splits.

| Model | New Indian phrasings | F1 | Real Indian SMS | Brier ↓ | Latency |
|---|---|---|---|---|---|
| **Logistic regression** (in use) | **96.2% ± 2.9** | **0.953** | **98.5%** | **0.030** | 0.17 ms |
| Linear SVM (calibrated) | 92.6% ± 1.9 | 0.906 | 97.8% | 0.051 | 0.20 ms |
| Naive Bayes | 86.7% ± 3.2 | 0.865 | 93.4% | 0.122 | 0.20 ms |

Exact scam-type accuracy is about 66%. The app's **How it works** tab shows the confusion matrix and the most influential words.

<div align="center"><img src="docs/model.png" width="700" alt="Model page"></div>

### Limitations

- **Real scam data is scarce.** The real Indian set holds only 23 scams, so scam examples are still mostly synthetic (138 templates in English, Hinglish and Hindi). Scam recall on real messages is lower than the synthetic results suggest.
- **Labels come from one reviewer.** The real-data labels come from rules plus my own reading, not from several independent annotators.
- **The hand-written test set is small** (30 messages), and some rules were refined after looking at its errors, so its 96.7% is optimistic.
- **The QR check reads only the code.** It can't tell whether a UPI ID belongs to the person it claims to.
- **Some scam types are hard to predict** (task jobs, loan apps) when their template is held out.

## API

Interactive documentation is served at `/docs`.

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/analyze` | `{"text": "..."}` → verdict, risk, type, red flags, links, entities, explanation |
| `POST` | `/api/batch` | `{"texts": [...]}` → up to 500 messages with a summary |
| `POST` | `/api/batch/csv` | CSV upload, one message per row |
| `POST` | `/api/link` | `{"url": "..."}` → link risk and reasons |
| `POST` | `/api/qr` | QR image → who it pays, how much, warning signs |
| `POST` | `/api/report` | `{"text", "sender", "medium"}` → ready-to-paste fraud report |
| `POST` | `/api/ocr` | Image → extracted text and analysis |
| `GET` | `/api/insights` | Evaluation report used by the UI |
| `POST` | `/api/feedback` | Store a correction for retraining |
| `GET` | `/health` | Status, model version and OCR availability |

```bash
curl -X POST localhost:8000/api/analyze -H "content-type: application/json" \
  -d '{"text": "Aapko Rs 2,499 cashback mila hai. Receive karne ke liye UPI PIN daaliye"}'
```

## Run it

```bash
make install   # install dependencies
make train     # build the data, compare 3 models, write reports/
make run       # start the app at http://localhost:8000
make test      # run the 67 tests
```

**Docker** (includes OCR): `make docker`, then open http://localhost:7860.

**Deploy for free:** create a Docker Space on Hugging Face and push this repository. The Dockerfile already uses port 7860.

## Project structure

```text
src/scamshield/
├── redflags.py    readable rule-based warning signs
├── links.py       URL risk: typo-squatting, look-alike characters, risky endings
├── qr.py          UPI QR decoding and scam check
├── report.py      ready-to-paste reports for Chakshu and cybercrime.gov.in
├── entities.py    phone numbers, UPI IDs, amounts, links, emails
├── model.py       model, score fusion and explanations
├── train.py       training, 3-model comparison, reports
└── api.py         FastAPI app (REST API and web UI)
web/index.html     single-page UI (no framework, self-hosted fonts)
data/              SMS corpora, relabelling script, Indian generator, hand-written test set
tests/             pytest suite
```

## Roadmap

- [x] Hindi (Devanagari) support for text and OCR
- [x] Evaluation on real Indian SMS, with adverts separated from scams
- [x] UPI QR check and ready-to-paste fraud reports
- [ ] Retrain on real reported scams collected through feedback
- [ ] Fine-tune MuRIL / IndicBERT and compare with this baseline
- [ ] WhatsApp / Telegram bot: forward a message, get a verdict

---

<div align="center">

ScamShield is an educational project and doesn't replace official guidance.<br>
If you've lost money, call **1930** right away or report at **[cybercrime.gov.in](https://cybercrime.gov.in)**.

</div>
