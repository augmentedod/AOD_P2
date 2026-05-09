# AOD — Augmented Operations Developer

<div align="center">

![AOD Banner](https://img.shields.io/badge/AOD-v2.0-blue?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.10+-green?style=for-the-badge&logo=python)
![License](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)
![Local First](https://img.shields.io/badge/Local--First-Offline%20Capable-orange?style=for-the-badge)
![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Windows%20%7C%20Linux-lightgrey?style=for-the-badge)

**A modular, local-first AI assistant built by three students from India.**  
*Built in class 11th. Zero budget. Two months.*

[Features](#features) · [Architecture](#architecture) · [Setup](#setup) · [Usage](#usage) · [Roadmap](#roadmap) · [Contributing](#contributing)

</div>

---

## What is AOD?

AOD is a **hybrid AI assistant** that runs primarily on your local machine using [Ollama](https://ollama.ai), with optional cloud fallback via [Groq](https://groq.com). It is designed to be:

- **Local-first** — works fully offline with a local LLM
- **Modular** — add/remove agents without touching core code
- **Private** — your data stays on your machine
- **Extensible** — built for students and developers to hack on
- **Free** — zero paid APIs required (Groq has a generous free tier)

> **Note:** AOD stands for *Augmented Operations Developer* — never "Average Order Value".

---

## Features

| Feature | Status | Details |
|---|---|---|
| Local LLM (Ollama) | ✅ | llama3, mistral, any Ollama model |
| Cloud Fallback (Groq) | ✅ | llama-3.1-8b-instant |
| Conversation History | ✅ | Rolling context window, configurable |
| Semantic Memory | ✅ | SQLite + local embeddings (nomic-embed-text) |
| Trash & Restore | ✅ | 30-day soft delete for memories |
| Voice TTS | ✅ | pyttsx3 (upgradeable to Coqui/Bark) |
| Voice STT | ✅ | Vosk (offline) |
| Web Search | ✅ | DuckDuckGo (no API key) |
| News Headlines | ✅ | Google News RSS (India focus) |
| App Launcher | ✅ | Cross-platform (macOS/Windows/Linux) |
| Async Task Queue | ✅ | asyncio priority queue, 3 workers |
| Task Cancellation | ✅ | Cancel running or queued tasks |
| WebSocket UI Bridge | ✅ | Real-time task monitor in browser |
| Ethical Recon Tools | ✅ | ping, dns, whois, nmap (authorized use only) |
| Intent Classification | ✅ | LLM-based + keyword fallback |
| Rotating Logs | ✅ | loguru (info + error files) |
| Cross-platform | ✅ | macOS, Windows, Linux |
| Image Processing | 🔜 | Pillow + OpenCV + rembg |
| Image Generation | 🔜 | Stable Diffusion (local) |
| Voice Cloning TTS | 🔜 | Coqui XTTS v2 |
| Fine-tuned AOD Model | 🔜 | LoRA fine-tune on your conversations |
| Mobile App | 🔜 | React Native |

---

## Architecture

```
User Input (CLI / WebUI)
         │
         ▼
     aod.py  ──────────────────────────────────────────┐
         │                                              │
         ▼                                              ▼
  intent_router.py                           memory_sqlite.py
  (LLM classify → keyword fallback)          (SQLite + embeddings)
         │
         ▼
  ┌──────────────────────────────────────────────────────┐
  │                   Agent Pool                         │
  ├──────────────────────────────────────────────────────┤
  │  TimeAgent    ─── date / time / Google News RSS      │
  │  WebAgent     ─── DuckDuckGo search (no API key)     │
  │  SystemAgent  ─── open apps (cross-platform)         │
  │  MailAgent    ─── email (placeholder → expandable)   │
  │  ContentAgent ─── summarize / draft / write          │
  │  ReconAgent   ─── ping / dns / whois / nmap (ethical)│
  └──────────────────────────────────────────────────────┘
         │
         ▼
  aod_hybrid.py
  ├── Local: Ollama (llama3) ← conversation history injected
  └── Cloud: Groq API       ← conversation history in messages[]
         │
         ▼
  TaskManager (asyncio)
  ├── Priority queue (3 workers)
  ├── Cancel flag per task
  └── WebSocket bridge → browser UI at :8766
         │
         ▼
  Response (text + optional voice)
```

### Key Design Decisions

| Decision | Reason |
|---|---|
| SQLite for memory | Zero infra, offline, fast for small datasets |
| Ollama for local LLM | Best local inference, easy model swap |
| Groq for cloud | Fastest free-tier inference (LPU chips) |
| asyncio task queue | Enables parallel tasks without heavy frameworks |
| No LangChain | Too heavy, too many abstractions for our use case |
| RSS for news | No API key, reliable, fast |
| DuckDuckGo for search | No API key, privacy-respecting |

---

## Setup

### Prerequisites

- Python 3.10+
- [Ollama](https://ollama.ai) installed and running
- Git

### 1. Clone the repo

```bash
git clone https://github.com/yourusername/aod.git
cd aod
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
pip install loguru  # for logging
```

### 3. Pull Ollama models

```bash
# Main chat model
ollama pull llama3

# Embedding model (for semantic memory)
ollama pull nomic-embed-text

# Vision model (for image understanding - optional)
ollama pull llava
```

### 4. Configure environment

```bash
cp v2/.env.example v2/.env
# Edit v2/.env and add your GROQ_API_KEY (free at console.groq.com)
```

```env
LOCAL_MODEL=llama3
CLOUD_MODEL=llama-3.1-8b-instant
GROQ_API_KEY=your_key_here
SPEECH_RATE=185
```

### 5. Run AOD

```bash
cd v2
python aod.py
```

---

## Usage

### Basic Chat

```
AOD> what is machine learning?
AOD> local: explain recursion      # force local model
AOD> cloud: write a haiku          # force cloud model
AOD> say hello world               # explicit chat prefix
```

### Memory

```
AOD> remember my exam is on 15th July
AOD> recall exam
AOD> mem                           # list all memories
AOD> forget #2                     # delete by index
AOD> forget ~exam                  # fuzzy delete
AOD> wipe memory                   # move all to trash
AOD> trash                         # view trash
AOD> restore #1                    # restore from trash
```

### Actions

```
AOD> open Spotify
AOD> open Chrome
AOD> search Python tutorials
AOD> gold rate in Mumbai
```

### Security (Authorized Use Only ⚠️)

```
AOD> ping google.com
AOD> dns example.com
AOD> whois github.com
AOD> portscan 192.168.1.1         # only on your own network!
AOD> traceroute 8.8.8.8
```

### Voice

```
AOD> speak Hello, I am AOD
AOD> listen
```

### Task Management (Multitask Mode)

```
AOD> [ENQ-ID] shown after every chat query
AOD> cancel <task_id>
AOD> status <task_id>
# Open http://127.0.0.1:8766 for visual task monitor
```

---

## Configuration

Edit `core/config.py` to change defaults:

```python
AODConfig(
    mode="free-first",          # free-first | auto | paid-only | local-only
    confirm_actions=True,       # ask before system actions
    default_model="llama3",     # local Ollama model
    fallback_model="llama-3.1-8b-instant",
    enable_memory=True,
    max_history_messages=10,    # rolling conversation context
    log_level="INFO",
)
```

---

## Running Tests

```bash
pip install pytest
pytest tests/ -v
```

---

## Project Structure

```
aod/
├── v2/
│   ├── aod.py                  # Main entry point + CLI loop
│   ├── aod_hybrid.py           # Local → Cloud routing + history
│   ├── aod_local_model.py      # Ollama interface
│   ├── aod_cloud_multi.py      # Groq API interface
│   ├── intent_router.py        # Intent routing
│   ├── memory_sqlite.py        # Semantic memory (SQLite)
│   ├── voice.py                # TTS + STT
│   ├── actions.py              # Cross-platform action helpers
│   ├── tools_gold.py           # Gold rate tool
│   └── settings.py             # .env loader
├── core/
│   ├── config.py               # Architectural constants
│   ├── conversation.py         # Rolling history manager
│   ├── intent_router.py        # Core intent classifier
│   ├── platform_utils.py       # Cross-platform launchers
│   ├── logger.py               # Loguru logging setup
│   ├── task_manager.py         # Async task queue
│   ├── task_cancel.py          # Cancellation helpers
│   ├── agent_pool.py           # Agent registry
│   ├── reflection.py           # Quality reflection loop
│   ├── ws_http_bridge.py       # WebSocket + HTTP UI bridge
│   └── agents/
│       ├── web_agent.py        # DuckDuckGo search
│       ├── content_agent.py    # Summarize / draft
│       ├── mail_agent.py       # Email (placeholder)
│       └── system_agent.py     # App launcher
├── agents/
│   ├── time_agent.py           # Date / time / news
│   ├── recon_agent.py          # Ethical security tools
│   ├── system_agent.py         # Cross-platform launcher
│   ├── web_agent.py            # Playwright-based (optional)
│   ├── mail_agent.py           # Email
│   └── content_agent.py        # Content generation
├── app/
│   └── main.py                 # Alternative entry point
├── tests/
│   └── test_aod.py             # pytest test suite
├── logs/                       # Auto-created, gitignored
├── requirements.txt
└── README.md
```

---

## Roadmap

### v2.1 (Next — 1 month)
- [ ] Image processing agent (Pillow + OpenCV + rembg)
- [ ] Image understanding (llava via Ollama)
- [ ] Coqui TTS upgrade (natural voice)
- [ ] Voice cloning (XTTS v2)

### v2.2 (2-3 months)
- [ ] Stable Diffusion image generation
- [ ] React web UI (replace terminal)
- [ ] Fine-tuned AOD model (LoRA on Colab)
- [ ] Android app (React Native)

### v3.0 (6 months)
- [ ] Multi-user support
- [ ] Plugin system (third-party agents)
- [ ] API server mode (FastAPI)
- [ ] Docker container

---

## Contributing

This project is built by students. All contributions welcome.

1. Fork the repo
2. Create your branch: `git checkout -b feature/my-feature`
3. Keep changes surgical — don't rewrite working modules
4. Add tests for new features
5. Submit a PR with clear description

**Adding a new agent:**
1. Create `agents/my_agent.py` with `can_handle(step)` and `run(step)` methods
2. Register it in `core/agent_pool.py`
3. Add intent keywords in `core/intent_router.py`
4. Write tests in `tests/test_aod.py`

---

## Team

Built with ❤️ in India by students in class 11th with zero budget.

- **Aryan** — Architecture, Core Systems
- **Om** — Agents, Integrations  
- **Divyansh** — Memory, Voice

---

## License

MIT License — free to use, modify, and distribute.

---

## Disclaimer

> The ReconAgent and security tools in AOD are provided for **educational purposes and authorized use only**.
> Only use on systems and networks you own or have explicit written permission to test.
> Unauthorized network scanning is illegal. The authors take no responsibility for misuse.

---

<div align="center">
<sub>AOD — Not just a chatbot. An agent.</sub>
</div>
