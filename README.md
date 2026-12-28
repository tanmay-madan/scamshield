<p align="center">
  <img src="docs/banner.png" alt="ScamShield: stop UPI scams before they cost you" width="100%">
</p>

<p align="center">
  <a href="https://huggingface.co/spaces/Tanmaymadan2724/scamshield"><img src="https://img.shields.io/badge/Try_the_live_demo-c4122f?style=for-the-badge" alt="Try the live demo"></a>
  <a href="#get-started-in-one-minute"><img src="https://img.shields.io/badge/Get_started-14284a?style=for-the-badge" alt="Get started"></a>
  <a href="#api"><img src="https://img.shields.io/badge/API_reference-4a5d7a?style=for-the-badge" alt="API reference"></a>
  <a href="#how-it-works"><img src="https://img.shields.io/badge/How_it_works-4a5d7a?style=for-the-badge" alt="How it works"></a>
</p>

<p align="center">
  <a href="https://github.com/tanmay-madan/scamshield/actions/workflows/ci.yml"><img src="https://github.com/tanmay-madan/scamshield/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.12-14284a" alt="Python 3.12">
  <img src="https://img.shields.io/badge/FastAPI-14284a" alt="FastAPI">
  <img src="https://img.shields.io/badge/scikit--learn-14284a" alt="scikit-learn">
  <img src="https://img.shields.io/badge/Docker-14284a" alt="Docker">
</p>

<br>

<p align="center">
  <img src="docs/demo.gif" alt="ScamShield catching a Hinglish UPI scam" width="800">
</p>

<p align="center"><sub>A Hinglish "cashback" message caught in real time: the UPI PIN request is marked, the risk climbs to 100 and the next steps appear.</sub></p>

<br>

## Why ScamShield

Fake KYC alerts, UPI "refunds", "new number" family emergencies, fake challans, APK files and "digital arrest" threats reach Indian phones every day, written in English, Hinglish or Hindi. Generic spam filters weren't built for them, and they can't tell a scam from an ordinary Airtel offer.

ScamShield gives every message one of three verdicts, **scam**, **advert** or **safe**, names the scam type (16 of them), and shows exactly why: the warning signs in the text, the risky links and what to do next.

<p align="center">
  <img src="docs/showcase.png" alt="ScamShield on desktop and phone" width="100%">
</p>

## Features

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/feature-qr.png" alt="UPI QR check">
      <h3>UPI QR check</h3>
      Scanning a QR and entering your PIN always <i>sends</i> money. Upload a QR sent "for a refund" and see who it really pays.
    </td>
    <td width="50%" valign="top">
      <img src="docs/feature-link.png" alt="Link check">
      <h3>Link forensics</h3>
      Spots look-alike domains such as <code>paytrn</code> and <code>amaz0n</code>, risky endings, shorteners and fake sub-domains.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/feature-report.png" alt="Fraud report">
      <h3>One-click reporting</h3>
      A ready-to-paste complaint for Chakshu or cybercrime.gov.in, with the sender, numbers and links filled in.
    </td>
    <td width="50%" valign="top">
      <img src="docs/feature-batch.png" alt="Batch scan">
      <h3>Batch scanning</h3>
      Check up to 500 messages from a CSV, see a summary and download the results.
    </td>
  </tr>
</table>

Also included: screenshot upload with OCR (English and Hindi, dark mode too), a mobile-friendly and keyboard-accessible interface, and a feedback button that stores corrections for retraining.

## Results

Every number comes from messages the model **never saw during training**.

| Result | What it measures |
|:--|:--|
| **98.4%** | accuracy on 667 real Indian SMS (scam, advert or safe) |
| **0%** | of real adverts flagged as scams, down from 98.6% with a two-label model |
| **97.4%** | accuracy on unseen Indian scam phrasings, averaged over 5 splits |
| **54 / 55** | hand-written challenge messages, including look-alike safe ones (`make challenge`) |
| **0.18 ms** | per message on a regular CPU |

**Known weakness:** public data has very few real Indian scams (23), so the model caught 4 of the 8 real scams in the test set. Collecting real reported scams is the top item on the roadmap. Full evaluation: [`reports/metrics.json`](reports/metrics.json).

<details>
<summary><b>Model comparison and dataset</b></summary>
<br>

Whole scam *templates* are held out, so a model can't score well by memorising phrasings.

| Model | New phrasings | F1 | Real Indian SMS | Brier ↓ | Latency |
|:--|:--|:--|:--|:--|:--|
| **Logistic regression** (in use) | **97.4% ± 1.7** | **0.973** | **98.4%** | **0.030** | 0.18 ms |
| Linear SVM (calibrated) | 95.5% ± 2.2 | 0.953 | 97.3% | 0.049 | 0.17 ms |
| Naive Bayes | 84.3% ± 4.6 | 0.858 | 92.8% | 0.135 | 0.17 ms |

The real messages come from the [Indian Telecom SMS Spam Collection](https://github.com/junioralive/india-spam-sms-classification) (MIT licence). Its *ham / spam* labels don't answer "is this a scam?", so [`data/label_real.py`](data/label_real.py) relabels each message as safe, advert or scam and records the reason in [`india_real_labeled.csv`](data/real/india_real_labeled.csv). Near-duplicates never appear on both sides of the split. Without this data in training, real-message accuracy drops to 76.6%.

Other limitations: the real-data labels come from one reviewer, the QR check can't confirm who owns a UPI ID, and naming the exact scam type among 16 is harder than spotting a scam (about 57% accurate on held-out phrasings).

</details>

## How it works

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

Character n-grams read Hinglish spellings and tricks like `K.Y.C` or `@ccount`. Score fusion means a calmly worded message with a fake link is still flagged.

## Get started in one minute

```bash
git clone https://github.com/tanmay-madan/scamshield.git && cd scamshield
make install && make train && make run
```

Open http://localhost:8000. Run `make test` for the 91 tests, or `make docker` to run everything, OCR included, at http://localhost:7860. The [live demo](https://huggingface.co/spaces/Tanmaymadan2724/scamshield) runs on a free Hugging Face Space.

## API

Interactive documentation is served at `/docs`.

```bash
curl -X POST localhost:8000/api/analyze -H "content-type: application/json" \
  -d '{"text": "Aapko Rs 2,499 cashback mila hai. Receive karne ke liye UPI PIN daaliye"}'
```

<details>
<summary><b>All endpoints</b></summary>
<br>

| Method | Endpoint | Description |
|:--|:--|:--|
| `POST` | `/api/analyze` | Verdict, risk, type, red flags, links, entities, explanation |
| `POST` | `/api/batch` | Up to 500 messages with a summary |
| `POST` | `/api/batch/csv` | CSV upload, one message per row |
| `POST` | `/api/link` | Link risk and reasons |
| `POST` | `/api/qr` | QR image: who it pays, how much, warning signs |
| `POST` | `/api/report` | Ready-to-paste fraud report |
| `POST` | `/api/ocr` | Image to text, then analysis |
| `GET` | `/api/insights` | Evaluation report used by the interface |
| `POST` | `/api/feedback` | Store a correction for retraining |
| `GET` | `/health` | Status, model version, OCR availability |

</details>

<details>
<summary><b>Project structure</b></summary>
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
└── api.py         FastAPI app (REST API and web interface)
web/index.html     single-page interface, no framework
data/              corpora, relabelling script, Indian generator, test set
tests/             pytest suite
```

</details>

## Roadmap

- [x] Hindi text and OCR
- [x] Real Indian SMS evaluation, adverts separated from scams
- [x] UPI QR check and fraud reports
- [x] 16 scam types, including "new number" family emergencies, APK files, fake challans and fake customer care
- [ ] Retrain on real reported scams from user feedback
- [ ] Fine-tune MuRIL or IndicBERT against this baseline
- [ ] WhatsApp and Telegram bot: forward a message, get a verdict

<br>

<p align="center">
  <sub>ScamShield is an educational project and doesn't replace official guidance.</sub><br>
  <b>Lost money to a scam? Call 1930 right away or report at <a href="https://cybercrime.gov.in">cybercrime.gov.in</a>.</b>
</p>
