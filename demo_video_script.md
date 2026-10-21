# 🦥 SlothBrief: 90-Second Demo Video Script

**Theme:** Hacktoberfest 2026 Week 3 – Slow and Steady ("Rewards Laziness")  
**Target Category:** Best Use of Gemma  
**Total Duration:** 90 Seconds  

---

### Scene 1: The Problem & The Sloth Hook (0:00 - 0:15)
- **Visual:** Screen opens on a phone screen or text file showing 300+ unread WhatsApp messages filled with *"Good morning"*, memes, and endless *"ok"* messages. A picture of a chill sloth sipping coffee in the corner.
- **Voiceover:**
  > *"Every morning, I wake up to over 300 unread messages in my college and flatmate WhatsApp groups. Ninety percent of it is good morning forwards and memes. But buried inside is usually an assignment deadline or a bill payment. Tomorrow is International Sloth Day, so I built SlothBrief: a local AI agent powered by Google Gemma that reads my group chats overnight so I don't have to."*

---

### Scene 2: The Architecture & Noise Pre-Filter (0:15 - 0:35)
- **Visual:** Terminal or Streamlit UI showing a WhatsApp export being parsed. Show the metric counters ticking: *Total messages: 45, Noise filtered: 70%, Words skipped: 420*.
- **Voiceover:**
  > *"SlothBrief runs 100% locally on my MacBook Air. First, our rule-based pre-filter strips out all the junk—greetings, stickers, and one-word replies—dropping over 70% of the token clutter without touching the LLM. That saves battery, speed, and inference memory."*

---

### Scene 3: The Gemma 3 Engine & "Needs You" (0:35 - 1:00)
- **Visual:** Streamlit UI displays the morning brief. Zoom in on the amber **🚨 Needs You** alert card:
  - 🗓️ DEADLINE: Due [2026-10-22 23:59] — *"Kal 11:59 pm tak submit karna hai"*
  - 💰 PAYMENT: Amount [₹899] — *"Wifi bill payment"*
  - ❓ QUESTION: *"Ishaan, did you check question 4?"*
- **Voiceover:**
  > *"Next, Google's open-weight Gemma 3 model analyzes the meaningful messages. Notice this Hinglish message: 'Kal 11:59 pm tak submit karna hai'. SlothBrief understands the context and automatically converts 'kal' into an exact calendar timestamp: October 22nd at 11:59 PM. It also pulls out money requests and questions directed specifically at me."*

---

### Scene 4: Grounding Guard & Privacy Guarantee (1:00 - 1:15)
- **Visual:** Show the terminal running `pytest tests/test_privacy.py` and `python eval.py` with 64 green passing tests. Show the badge: *100% Localhost / 0 Network Egress*.
- **Voiceover:**
  > *"What about hallucinations? SlothBrief includes an Evidence Grounding Filter that rejects any task that can't be verbatim-verified against the original text. And because it runs entirely on local Gemma, private personal chats never leave my machine. We even wrote a privacy test that blocks any network connection outside localhost."*

---

### Scene 5: Overnight Automation & The Lazy Payoff (1:15 - 1:30)
- **Visual:** macOS desktop clock hits 7:00 AM. A native macOS notification slides in: *"🦥 SlothBrief Morning Digest: 3 groups read. 2 items need you. ~28 min saved."* Cut to Streamlit UI with the coffee icon.
- **Voiceover:**
  > *"Thanks to a simple macOS launchd schedule, this runs automatically at 7:00 AM while I sleep. By the time I wake up, my tea is hot, my deadlines are logged, and I just saved 30 minutes of doom-scrolling. Be a sloth, stay lazy, and let Gemma do the work. Check out the link below on GitHub and DEV.to!"*
