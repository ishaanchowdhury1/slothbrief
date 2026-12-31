# 🦥 SlothBrief

[![Tests](https://github.com/ishaanchowdhury1/slothbrief/actions/workflows/tests.yml/badge.svg)](https://github.com/ishaanchowdhury1/slothbrief/actions/workflows/tests.yml)

**Read your group chats overnight so you don't have to.**

Live demo: https://slothbrief-demo.streamlit.app/ (demo mode, scripted summary)

A local-first WhatsApp chat summariser. It reads exported group chats on your computer, drops the noise, and shows a short brief plus a "Needs You" list: deadlines, payment requests and questions aimed at you. The AI part uses Gemma 3 4B through Ollama.

Built for the DEV Hacktoberfest Open-Source AI Challenge, Week 3 ("Slow and Steady").

**Status: working prototype.** Tested on three small fake chats, not on real group chats at scale.

## The problem

Group chats bury useful items under greetings, memes and "ok"/"👍" replies. SlothBrief pulls out the few things that matter: an assignment deadline ("kal 11:59 pm tak submit karna hai"), a payment request ("please send ₹500 for wifi via GPay"), or a question addressed to you ("Ishaan, did you push the commit?").

## How it works

```mermaid
flowchart TD
    A["WhatsApp export (.txt)"] --> B["Parser (Android / iOS)"]
    B --> C["ChatStore (SQLite, de-duplication)"]
    C --> D["Noise filter (no LLM)"]
    D --> E["Chunker + map-reduce summary"]
    E --> F["Local Ollama (gemma3:4b)"]
    F --> G["Summary and highlights"]
    D --> H["'Needs You' extractor (rules)"]
    H --> I["Hinglish relative-date resolver"]
    G & H --> L["Grounding check"]
    L --> M["Streamlit morning brief"]
    L --> N["Overnight runner (macOS launchd, 7 AM)"]
    N --> O["macOS notification"]
```

## Features

- **Noise filter (no LLM):** removes greetings, standalone emojis, "<Media omitted>" lines, deleted messages and one-word acknowledgements. It keeps messages with question marks, links, numbers, amounts, dates or your names.
- **"Needs You" extraction:** rule-based detection of deadlines, UPI/GPay/Splitwise payment requests and direct questions or mentions of your name and nicknames.
- **Hinglish dates:** resolves words like "kal", "parso", "today" and "shaam 5 baje" into real dates, relative to when the message was sent.
- **Grounding check:** every extracted item must include a quote that appears in the chat text. Items whose quote is not found are dropped and counted. This stops invented quotes. It does **not** prove the task itself is correct.
- **Structured model output:** the model's JSON is validated with Pydantic, with one repair retry.
- **Overnight run:** `overnight.py` processes new exports in `~/SlothBrief/inbox/` and sends a macOS notification. A launchd example is in `com.ishaan.slothbrief.plist`.
- **Local history:** summaries and message cursors are stored in SQLite.

## Privacy

Summaries run on your own Ollama server, so chat text is not sent to a cloud AI service. `tests/test_privacy.py` runs the parser, noise filter, extractor, grounding check and database code with every non-local network connection blocked. This is a useful regression check, not a formal guarantee. It does not exercise the Ollama call or the Streamlit server itself.

## Limitations

- Only tested on three small, fake sample chats in `sample_data/`.
- `eval.py` reports message counts, time saved and local model speed for those chats. It is **not** an accuracy benchmark.
- "Minutes saved" is an estimate: skipped words divided by 200 words per minute.
- The date and payment extraction rules cover common patterns and will miss others.
- Gemma 3 4B can write a wrong or vague summary. Check anything important.
- The overnight runner and notifications are macOS only. The rest runs on Linux too.

## Quick start

Requires Python 3.11+ and [Ollama](https://ollama.com).

```bash
ollama pull gemma3:4b

git clone https://github.com/ishaanchowdhury1/slothbrief.git
cd slothbrief
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

./run_app.sh
```

Open http://localhost:8501 and upload a WhatsApp export, or try the files in `sample_data/`.

### Demo mode (no Ollama required)

To run the Streamlit app without Ollama (for example on Streamlit Community Cloud):

```bash
SLOTHBRIEF_DEMO=1 streamlit run slothbrief/app.py
```

Demo mode activates when `SLOTHBRIEF_DEMO=1` is set, or automatically if the local Ollama server is unreachable. It loads the three fake chats from `sample_data/` via the **Load sample chat** selector and clearly labels its output **"Demo mode: scripted summary, no AI model"**.

In demo mode, only the Ollama summary step is replaced with a deterministic scripted summary (it is **not** output from Gemma 3 4B). Parsing, the noise filter, the "Needs You" extractor, Hinglish relative-date resolution, metrics, and the grounding check all run for real.

![SlothBrief demo overview showing the demo banner, sample chat selector, metrics, and Needs You section](docs/demo-overview.png)

![SlothBrief Needs You cards and scripted Group Update for the Flatmates sample chat](docs/demo-needs-you.png)

### Overnight run (macOS)

```bash
python overnight.py --inbox sample_data --briefs briefs
```

To run it daily at 7 AM, edit the paths in `com.ishaan.slothbrief.plist` (replace `YOUR_USERNAME`), copy it to `~/Library/LaunchAgents/`, then run `launchctl load ~/Library/LaunchAgents/com.ishaan.slothbrief.plist`.

## Tests

```bash
python -m pytest -v
```

92 tests cover the parser, noise filter, action extraction, Hinglish deadline resolution, grounding check, model JSON repair retry, demo mode (including a Streamlit smoke check), metrics, store deduplication and the local-network check. They do not need Ollama. `python eval.py` does need Ollama running.

## Project structure

```text
slothbrief/
  parser.py        WhatsApp .txt parser (Android, iOS, multi-line)
  noise_filter.py  Pre-filter, no LLM
  actions.py       "Needs You" rules, Hinglish dates, grounding check
  demo.py          Demo mode detection and scripted summaries (no Ollama)
  summarizer.py    Map-reduce chunk summariser
  llm.py           Ollama client with Pydantic validation
  metrics.py       Words skipped and time saved
  store.py         SQLite de-duplication and history
  prompts.py       Prompt templates
  app.py           Streamlit morning brief
overnight.py       Headless runner and macOS notification
eval.py            Counts and speed report on the sample chats
tests/             pytest suite
sample_data/       Fake demo chats
```

## Author and licence

Ishaan Chowdhury, B.Tech CSE student, Kolkata. MIT licence.
