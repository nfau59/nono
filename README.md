<p align="center"><img src="nono/web/icon.svg" width="88" alt="NONO"></p>

<h1 align="center">NONO</h1>

<p align="center"><b>A local-first personal assistant workbench.</b><br>
Chat in your own style, with a knowledge base, long-term memory, background agents,<br>a self-improvement loop and a usage dashboard — all on your own computer.</p>

<p align="center"><a href="README.zh-CN.md">中文</a> · <a href="#install">Install</a> · <a href="#how-it-works">How it works</a></p>

<p align="center"><img src="docs/chat.png" width="860" alt="Chat"></p>

## Why NONO

Most assistants are a chat box in someone else's cloud. NONO is a small workbench you run yourself:

- **One sentence is enough.** You just talk. NONO decides whether to answer, remember something, look in your notes, or hand a bigger job to an agent — you never pick a mode.
- **Bring any brain.** OpenAI, Claude, DeepSeek, OpenRouter, a local Ollama, or any OpenAI-compatible endpoint. Switch anytime.
- **Your data stays home.** Conversations, memory and the knowledge index live in one folder (`~/.nono`). Nothing is sent anywhere except to the model you choose.
- **Zero dependencies.** Pure Python standard library + a no-build web app. Installs in seconds, runs on macOS, Linux and Windows.
- **Starts in demo mode.** No key needed to look around; a guided setup walks you through the rest.

## Features

| | |
|---|---|
| 💬 **Chat & style** | Streaming chat with Markdown. Pick a tone (concise, friendly, teacher, professional), name your assistant, add standing instructions. |
| 📚 **Knowledge base** | Drop files in or point NONO at folders (Markdown, text, code, HTML…). Incremental full-text index with CJK support; relevant notes are pulled into answers automatically. |
| 🧠 **Memory** | NONO remembers lasting facts and preferences you mention. View, edit, pin or delete every memory. |
| ⚡ **Agents** | Longer jobs run in the background on **Claude Code, Codex, Gemini CLI, opencode** (auto-detected) or any command you add. No agent installed? Your model does the task. Results come back into the chat. |
| 🌱 **Self-improvement** | 👍 / 👎 any reply. A correction becomes a proposed *lesson*; once you adopt it, it shapes every future answer. "Reflect" distils recent feedback into new lessons. |
| 📊 **Dashboard** | Messages and tokens per day, task success rate, satisfaction, model and agent usage. |
| 📱 **Apps** | Native macOS app, installable web app (PWA) for phone and desktop, or just a browser tab. |

<p align="center">
  <img src="docs/onboarding.png" width="420" alt="Onboarding">
  <img src="docs/dashboard.png" width="420" alt="Dashboard">
</p>
<p align="center">
  <img src="docs/memory.png" width="420" alt="Memory and lessons">
  <img src="docs/knowledge.png" width="420" alt="Knowledge base">
</p>

## Install

**macOS app** — download `NONO-macOS.zip` from [Releases](https://github.com/nfau59/nono/releases), unzip, move `NONO.app` to Applications. The first time, right-click → **Open** (the app is not notarized). It needs Python 3.9+ (`brew install python` or [python.org](https://www.python.org/downloads/)).

**Any system, one line:**

```sh
curl -fsSL https://raw.githubusercontent.com/nfau59/nono/main/install.sh | sh
nono
```

**With pip / pipx / uv:**

```sh
pipx install git+https://github.com/nfau59/nono     # or: uv tool install git+https://github.com/nfau59/nono
nono
```

**From source:** `git clone https://github.com/nfau59/nono && cd nono && python3 -m nono`

NONO opens at <http://127.0.0.1:8130> and starts the welcome guide.

### On your phone

```sh
nono --host 0.0.0.0
```

Open the printed link on your phone (same Wi-Fi, or over [Tailscale](https://tailscale.com)), then **Add to Home Screen**. Access from other devices always requires the token in that link.

## How it works

```mermaid
flowchart LR
  U([You]) -->|one sentence| C[Conversation loop]
  C --> P[Persona & style]
  C --> M[(Memory)]
  C --> L[(Adopted lessons)]
  C --> K[(Knowledge index)]
  C <-->|stream + tools| B{{Model<br>OpenAI · Claude · DeepSeek · Ollama · …}}
  B -- remember --> M
  B -- search_knowledge --> K
  B -- delegate_task --> A[Agent runner<br>Claude Code · Codex · Gemini · custom · model]
  A -->|result| C
  U -->|👍 / 👎| R[Reflection] -->|proposed| L
  C & A --> D[Dashboard]
```

Each message builds a system prompt from your persona, tone, relevant memories, adopted lessons and matching notes. The model streams its answer and may call three tools — `remember`, `search_knowledge`, `delegate_task`. Delegated tasks run as background processes in a working folder (`~/nono-workspace`); when they finish, the result is posted back into the conversation.

| Module | Role |
|---|---|
| `nono/models.py` | Provider connectors with one streaming + tool-call format |
| `nono/assistant.py` | Conversation loop, system prompt, tools |
| `nono/knowledge.py` | Folder indexing and search (SQLite FTS5, CJK bigrams) |
| `nono/memory.py` | Long-term memory |
| `nono/agents.py` | Agent detection and background task runner |
| `nono/reflect.py` | Feedback → lessons |
| `nono/stats.py` | Dashboard numbers |
| `nono/server.py` | HTTP API, live events, web app |
| `nono/web/` | The web app (vanilla JS, no build step) |
| `app/macos/` | Native macOS shell (Swift + WKWebView) |

### Data

Everything lives in `~/.nono` (override with `NONO_HOME` or `--data`):

```
config.json      settings (file mode 600; API keys never leave this file except to your model provider)
nono.db          conversations, memory, tasks, lessons, usage (SQLite)
knowledge/       files you dropped into the knowledge base
tasks/           agent logs
```

Back it up by copying the folder. Delete it to start fresh.

### Security

- Binds to `127.0.0.1` by default. Non-local access needs the access token.
- Requests with a foreign `Origin`, or a non-local `Host` header (DNS rebinding), are refused without the token.
- Agents run real commands on your computer, in the working folder you choose. Add flags such as `--permission-mode` per agent under **Settings → Agents** to control what they may do.

## Customise

- **Any OpenAI-compatible server** (vLLM, LM Studio, llama.cpp, LiteLLM…): pick **Custom** and enter the base URL.
- **Your own agent**: **Settings → Agents → Custom agent**, e.g. `aider --message {prompt}`.
- **Data folder**: `nono --data /path/to/folder`.
- `nono doctor` checks Python, the model connection and installed agents.

## Develop

```sh
python3 -m unittest discover -s tests -v    # no dependencies needed
python3 -m nono --data /tmp/nono-dev         # a throwaway profile
sh app/macos/build.sh                        # build NONO.app (needs Xcode Command Line Tools)
```

Ideas that would fit well: PDF/Docx import, vector search as an optional extra, calendar and email connectors, voice input, scheduled tasks.

## License

[Apache-2.0](LICENSE)
