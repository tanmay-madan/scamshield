<div align="center">

<h1>🛡️ ScamShield</h1>

<p><b>Know if a message is a scam before you tap, pay or share an OTP.</b></p>

<p>Explainable scam detection for Indian SMS, WhatsApp messages and UPI QR codes,<br>in English, Hinglish and Hindi.</p>

[![CI](https://github.com/tanmay-madan/scamshield/actions/workflows/ci.yml/badge.svg)](https://github.com/tanmay-madan/scamshield/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776ab?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-f7931e?logo=scikitlearn&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ed?logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/tests-67%20passing-2ea44f)

<br>

<img src="docs/hero.png" width="880" alt="ScamShield home page">

</div>

<br>

## ✨ Highlights

<table>
<tr>
<td width="33%" valign="top"><b>🇮🇳 Built for India</b><br>Fake KYC, UPI "refunds", task jobs, digital arrest and stock-tip groups, in English, Hinglish and Hindi.</td>
<td width="33%" valign="top"><b>🔍 Explains every verdict</b><br>Warning signs are highlighted in the message itself, with the words that drove the score.</td>
<td width="33%" valign="top"><b>📢 Adverts aren't scams</b><br>A third verdict for promotions, so an Airtel offer is never flagged as fraud.</td>
</tr>
<tr>
<td width="33%" valign="top"><b>🔗 Link forensics</b><br>Catches look-alike domains like <code>paytrn</code> and <code>amaz0n</code>, risky endings, shorteners and fake sub-domains.</td>
<td width="33%" valign="top"><b>📱 QR and screenshots</b><br>Reads UPI QR codes and WhatsApp screenshots (OCR, dark mode included).</td>
<td width="33%" valign="top"><b>📝 One-click reporting</b><br>A ready-to-paste complaint for Chakshu or cybercrime.gov.in, details filled in.</td>
</tr>
</table>

## 🎯 See it work

A real response from the API, trimmed:

```text
"Aapko Rs 2,499 cashback mila hai. Receive karne ke liye UPI PIN daaliye: http://paytrn-refund.xyz"
```

```json
{
  "verdict": "scam",
  "risk_score": 100,
  "category_name": "UPI refund / collect-request trick",
  "red_flags": [
    "Asks for your UPI PIN to receive money",
    "Promises prizes, cashback or easy money",
    "Suspicious or shortened link"
  ],
  "links": [{
    "domain": "paytrn-refund.xyz",
    "risk": 100,
    "reasons": [
      "Looks like a misspelling of 'paytm' (typo-squatting)",
      "Cheap / high-abuse domain ending (.xyz)",
      "Not encrypted (http, not https)"
    ]
  }]
}
```

## 🖼️ Screens

<table>
<tr>
<td width="50%" valign="top"><img src="docs/qr.png" alt="UPI QR check"><br><sub><b>UPI QR check</b>: who the code really pays, and why that's a trap</sub></td>
<td width="50%" valign="top"><img src="docs/report.png" alt="Fraud report"><br><sub><b>Fraud report</b>: ready to paste into Chakshu or cybercrime.gov.in</sub></td>
</tr>
</table>

<table>
<tr>
<td width="33%" valign="top"><img src="docs/verdict.png" alt="Full verdict"><br><sub><b>Full verdict</b>: warning signs, link risk and what to do</sub></td>
<td width="33%" valign="top"><img src="docs/batch.png" alt="Batch scan"><br><sub><b>Batch scan</b>: up to 500 messages from a CSV</sub></td>
<td width="33%" valign="top"><img src="docs/mobile.png" alt="Mobile view"><br><sub><b>Mobile</b>: responsive and keyboard-accessible</sub></td>
</tr>
</table>

## 📊 Results

Measured only on data the model **never saw in training**.

| Test | Result |
|:--|:--|
| Real Indian SMS · scam / advert / safe | **98.5%** accuracy |
| Real adverts flagged as scams | **0%** <sub>(a two-label model flagged 98.6%)</sub> |
| New Indian scam phrasings · 5 held-out splits | **96.2% ± 2.9** accuracy · **0.953** F1 |
| Real UK SMS · SMS Spam Collection test set | **99.6%** accuracy |
| Real Indian scams caught | **4 of 8** · the weak spot, see below |

<details>
<summary><b>Model comparison</b></summary>
<br>

Whole scam *templates* are held out, so a model can't score well by memorising phrasings.

| Model | New phrasings | F1 | Real Indian SMS | Brier ↓ | Latency |
|:--|:--|:--|:--|:--|:--|
| **Logistic regression** ✅ | **96.2% ± 2.9** | **0.953** | **98.5%** | **0.030** | 0.17 ms |
| Linear SVM (calibrated) | 92.6% ± 1.9 | 0.906 | 97.8% | 0.051 | 0.20 ms |
| Naive Bayes | 86.7% ± 3.2 | 0.865 | 93.4% | 0.122 | 0.20 ms |

Logistic regression is the most accurate, the best calibrated, and lets the app show every word's effect. Exact scam-type accuracy is about 66%. Full numbers: [`reports/metrics.json`](reports/metrics.json).

<img src="docs/model.png" width="700" alt="Model page">

</details>

<details>
<summary><b>The real Indian dataset</b></summary>
<br>

1,594 real SMS from Indian phones, from the [Indian Telecom SMS Spam Collection](https://github.com/junioralive/india-spam-sms-classification) (MIT licence). Its *ham / spam* labels don't answer "is this a scam?", so [`data/label_real.py`](data/label_real.py) relabels every message as **safe**, **advert** or **scam**, keeping the reason for each change in [`india_real_labeled.csv`](data/real/india_real_labeled.csv). This uncovered hundreds of "ham" messages from a WhatsApp stock-tip scam group.

667 messages are held out, and near-duplicates never appear on both sides of the split. Without this data in training, accuracy drops to 74.4%.

</details>

### ⚠️ Limitations

- **Real scams are scarce.** Only 23 real Indian scams are available, so training relies on 138 synthetic templates and real-world scam recall is lower than the synthetic numbers suggest.
- **One reviewer labelled the real data**, using rules plus manual reading.
- **The QR check reads only the code.** It can't confirm who owns a UPI ID.
- **Scam-type prediction is weaker** for task-job and loan-app scams.

## ⚙️ How it works

```mermaid
flowchart LR
    M([Message]) --> R[11 red-flag rules]
    M --> T[Word + character<br/>TF-IDF features]
    M --> L[Link analyzer]
    T --> LG[Logistic regression]
    LG --> V([Verdict: safe · advert · scam])
    LG --> C[Scam type<br/>11 classes]
    L --> F[Score fusion]
    LG --> F
    F --> S([Risk score 0–100])
    R --> E[Highlighted<br/>warning signs]
```

Character n-grams handle Hinglish spellings and tricks like `K.Y.C` or `@ccount`. Score fusion means a calmly worded message with a typo-squatted link still gets flagged.

## 🚀 Quick start

```bash
git clone https://github.com/tanmay-madan/scamshield.git && cd scamshield
make install    # dependencies
make train      # build data, compare 3 models, write reports/
make run        # → http://localhost:8000
make test       # 67 tests
```

**Docker** with OCR: `make docker` → http://localhost:7860 &nbsp;·&nbsp; **Free hosting:** push to a Hugging Face Docker Space (port 7860 is already set).

<details>
<summary><b>🔌 API reference</b></summary>
<br>

Interactive docs at `/docs`.

| Method | Endpoint | Description |
|:--|:--|:--|
| `POST` | `/api/analyze` | Verdict, risk, type, red flags, links, entities, explanation |
| `POST` | `/api/batch` | Up to 500 messages with a summary |
| `POST` | `/api/batch/csv` | CSV upload, one message per row |
| `POST` | `/api/link` | Link risk and reasons |
| `POST` | `/api/qr` | QR image → who it pays, how much, warning signs |
| `POST` | `/api/report` | Ready-to-paste fraud report |
| `POST` | `/api/ocr` | Image → extracted text and analysis |
| `GET` | `/api/insights` | Evaluation report used by the UI |
| `POST` | `/api/feedback` | Store a correction for retraining |
| `GET` | `/health` | Status, model version, OCR availability |

```bash
curl -X POST localhost:8000/api/analyze -H "content-type: application/json" \
  -d '{"text": "Aapko Rs 2,499 cashback mila hai. Receive karne ke liye UPI PIN daaliye"}'
```

</details>

<details>
<summary><b>📁 Project structure</b></summary>
<br>

```text
src/scamshield/
├── redflags.py    rule-based warning signs
├── links.py       URL risk: typo-squatting, look-alike characters, risky endings
├── qr.py          UPI QR decoding and scam check
├── report.py      reports for Chakshu and cybercrime.gov.in
├── entities.py    phone numbers, UPI IDs, amounts, links, emails
├── model.py       model, score fusion and explanations
├── train.py       training, model comparison, reports
└── api.py         FastAPI app (REST API and web UI)
web/index.html     single-page UI, no framework
data/              corpora, relabelling script, Indian generator, hand-written test set
tests/             pytest suite
```

</details>

## 🗺️ Roadmap

- [x] Hindi (Devanagari) text and OCR
- [x] Real Indian SMS evaluation, adverts separated from scams
- [x] UPI QR check and fraud reports
- [ ] Retrain on real reported scams from user feedback
- [ ] Fine-tune MuRIL / IndicBERT against this baseline
- [ ] WhatsApp / Telegram bot: forward a message, get a verdict

<br>

<div align="center">

<sub>ScamShield is an educational project and doesn't replace official guidance.</sub><br>
<b>Lost money to a scam? Call 1930 right away or report at <a href="https://cybercrime.gov.in">cybercrime.gov.in</a>.</b>

</div>
