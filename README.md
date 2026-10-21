# 🦥 SlothBrief

> **"Read your group chats overnight so you don't have to."**  
> Built for the **DEV Hacktoberfest Open-Source AI Challenge: Week 3 – Slow and Steady**  
> *Target Category: Best Use of Gemma*

[![Tests](https://img.shields.io/badge/pytest-64%20passed-brightgreen.svg)](#testing--privacy-verification)
[![Model](https://img.shields.io/badge/Model-Google%20Gemma%203%20(4B)-blue.svg)](https://ai.google.dev/gemma)
**Local-first:** Ollama inference runs on your machine.
[![License](https://img.shields.io/badge/License-Apache%202.0-lightgrey.svg)](LICENSE)

---

## ☕ Why SlothBrief?

Group chats can bury useful deadlines, questions, and payment reminders in everyday chatter.
- Good morning forwards & sunset photos
- Memes & sticker spam
- Endless chains of *"ok"*, *"done"*, *"👍"*

Hidden underneath that pile are the **3 things that actually matter**:
1. An academic assignment deadline: *"kal 11:59 pm tak submit karna hai"*
2. A bill payment due: *"Please send ₹500 for wifi via GPay"*
3. Someone directly asking you a question: *"Ishaan, did you push the commit?"*

**SlothBrief channels your inner sloth.** It runs locally on your Mac while you sleep, filters out the clutter, reads group chats using a local **Google Gemma 3** model, resolves relative deadlines into real calendar dates, and delivers a 2-line executive digest + an actionable **"Needs You"** alert at 7:00 AM.

---

## 🏗️ Architecture

```mermaid
flowchart TD
    A["WhatsApp Export (.txt)"] --> B["Parser (Android / iOS)"]
    B --> C["ChatStore (SQLite Deduplication)"]
    C --> D["Noise Filter (Zero-LLM Heuristic)"]
    D -- "Filters obvious chat noise" --> E["Chunker & Map-Reduce"]
    E --> F["Local Ollama (Gemma 3:4b)"]
    F --> G["Summary & Highlights"]
    D --> H["'Needs You' Extractor"]
    H --> I["Hinglish Relative Date Resolver"]
    H --> J["Payment Amount Extractor (₹/Rs)"]
    H --> K["User Mentions & Direct Asks"]
    G & H --> L["Grounding Guard (Hallucination Filter)"]
    L --> M["Morning Brief Cards (Streamlit UI)"]
    L --> N["Overnight Headless Runner (7 AM launchd)"]
    N --> O["macOS Native Notification"]
```

---

## ✨ Key Features

### 1. 🚨 "Needs You" First
Instead of burying tasks inside a wall of text, SlothBrief pulls out what requires your personal attention:
- **Hinglish Relative Deadlines:** Automatically resolves *"kal 11:59 pm tak"* sent on Oct 21 into `2026-10-22 23:59`. Handles *"parso"*, *"today"*, *"shaam 5 baje"*, and 24h formats.
- **Payment Dues:** Detects UPI, GPay, and Splitwise requests (`₹899 wifi bill`, `₹350 snacks`).
- **Direct Questions & Mentions:** Flags questions addressed to your configured name/nicknames.

### 2. 🛡️ Grounding Guard (Evidence Grounding Guard)
LLMs occasionally hallucinate tasks. SlothBrief implements an strict **Evidence Grounding Filter**:
- Every extracted task must provide verbatim snippet evidence from the raw export.
- Any model output whose evidence cannot be substring-verified in the source message corpus is discarded.
- Logs dropped hallucinations for total transparency.

### 3. ⚡ Local Noise Pre-Filter (Reduces input with a heuristic pre-filter)
Runs a zero-cost heuristic filter *before* LLM inference:
- Strips forwarded greetings, standalone emojis, sticker notices (`<Media omitted>`), deleted messages, and single-word acknowledgments (`ok`, `k`, `done`, `👍`).
- Preserves messages with question marks, URLs, numbers, amounts, dates, or personal names.

### 4. 🔒 Zero-Network Privacy Guarantee
Your private personal and family chats **never touch a third-party server or cloud API**.
Uses a local Ollama model for inference; the privacy test covers the Python pipeline it exercises.
- Verified by a strict automated test (`tests/test_privacy.py`) that monkeypatches the OS socket layer to fail if any external connection is attempted.

### 5. ⏰ 7:00 AM Automated Overnight Run
Includes a native macOS `launchd` plist (`com.ishaan.slothbrief.plist`) and headless runner (`overnight.py`):
- Drops export files into `~/SlothBrief/inbox/`.
- Processes new messages at 7:00 AM daily.
- Sends a macOS desktop banner notification: *"3 groups read. 2 items need you. ~24 min saved."*

---

## 📊 Local Gemma 3 vs Closed Cloud APIs

| Metric | Local Gemma 3:4b (SlothBrief) | Closed Cloud LLMs (GPT-4o / Claude) |
|---|---|---|
| **Privacy & Egress** | **Local Ollama inference; zero chat history leaves your Mac** | Leaks private chat exports to third-party servers |
| **Running Cost** | **$0.00 Forever (free open weights)** | Recurring API billing ($0.02 - $0.06 per daily export) |
| **Offline Operation** | **Works on airplane mode / no Wi-Fi** | Fails without active internet connection |
| **RAM Footprint** | ~3.3 GB (fits easily on MacBook Air) | N/A (runs on cloud servers) |
| **Evidence Grounding** | **Strict Grounding Guard rejects unsupported tasks** | Prone to conversational hallucination |
| **Customizability** | **Local prompt tuning & model swappability** | Locked into vendor terms and rate limits |

---

## 🚀 Quickstart

### 1. Prerequisites
- macOS (tested on Apple Silicon M-series) or Linux
- Python 3.11+
- [Ollama](https://ollama.com/) installed and running:
  ```bash
  ollama pull gemma3:4b
  ```

### 2. Setup
```bash
git clone https://github.com/ishaan-sloth/slothbrief.git
cd slothbrief

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Run the Streamlit Interface
```bash
./run_app.sh
```
Or:
```bash
streamlit run slothbrief/app.py
```
Open [http://localhost:8501](http://localhost:8501) in your browser. You can upload any WhatsApp export or test immediately with the included sample datasets.

### 4. Headless Overnight Run
```bash
python overnight.py --inbox sample_data --briefs briefs
```
Daily briefs are saved to `briefs/YYYY-MM-DD.md` and trigger a macOS system notification.

---

## 🧪 Testing & Privacy Verification

Run the entire automated test suite (64 unit and integration tests):
```bash
python -m pytest -v
```

Run the benchmark evaluation script:
```bash
python eval.py
```

---

## 📁 Repository Structure

```
SlothBrief/
├── slothbrief/
│   ├── parser.py          # WhatsApp .txt export parser (iOS/Android/multiline)
│   ├── noise_filter.py    # Zero-LLM pre-filter (greetings, emojis, forwards)
│   ├── actions.py         # 'Needs You' extraction + Hinglish date resolver + Grounding guard
│   ├── summarizer.py      # Map-reduce chunk summarizer
│   ├── llm.py             # Ollama client with Pydantic JSON validation
│   ├── metrics.py         # Words skipped & time-saved calculator
│   ├── store.py           # SQLite message deduplication & cursor tracking
│   ├── prompts.py         # System prompt templates
│   └── app.py             # Streamlit morning dashboard & history viewer
├── overnight.py           # Headless 7:00 AM runner + macOS notification
├── com.ishaan.slothbrief.plist # macOS launchd automation daemon
├── eval.py                # Evaluation benchmark suite
├── tests/                 # 64 pytest cases (privacy, parser, actions, noise, store)
├── sample_data/           # Curated realistic fake demo exports (DSA, GDG Club, Flatmates)
├── run_app.sh             # One-click start script
└── README.md
```

---

## 🏆 Hacktoberfest 2026 Submission

- **Challenge:** [Hacktoberfest Open-Source AI Challenge: Week 3 (Slow & Steady)](https://dev.to/challenges/hacktoberfest-week3-2026-10-19)
- **Category:** Best Use of Gemma
- **Author:** Ishaan (B.Tech student, Kolkata, India)
- **License:** Apache 2.0
