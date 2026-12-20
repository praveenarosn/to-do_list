# MeetNote — Local AI Meeting Notes → PDF

Turn messy meeting notes, transcript files, or audio recordings into clean,
professionally formatted PDF minutes. **Everything runs locally** — your notes
never leave your machine.

![stack](https://img.shields.io/badge/AI-Ollama%20(local)-2f5d8a) ![stack](https://img.shields.io/badge/PDF-ReportLab-2f5d8a) ![stack](https://img.shields.io/badge/UI-FastAPI%20%2B%20Vanilla%20JS-2f5d8a)

## Features

- **Paste text**, **upload files** (`.txt`, `.md`, `.pdf`, `.docx`), or **drop audio** (`.mp3`, `.wav`, `.m4a`, `.flac`, `.ogg`).
- **Local AI structuring** via [Ollama](https://ollama.com) — extracts title, date, attendees, executive summary, key discussion, decisions, action items (owner + due date), open questions, and next steps.
- **Graceful fallback**: if Ollama isn't running, a built-in extractive parser still produces usable structured notes.
- **Editable review screen** — fix anything the AI got wrong before exporting.
- **Minimal clean PDF** — title block, section headings, action-item table, page numbers. Generated with ReportLab (pure Python, no system dependencies).
- **Local audio transcription** with OpenAI Whisper (`openai-whisper`, runs offline after the first model download).
- **History library** in a local SQLite file (`meetings.db`) — re-open and re-download any past meeting.

## Requirements

- Python 3.10+ (tested on 3.10)
- [Ollama](https://ollama.com/download) for the AI features (optional but recommended)
- `ffmpeg` on your PATH for broad audio format support (optional; `.wav` works without it)

## Quick start

```powershell
# 1. Install Python dependencies
python -m pip install -r requirements.txt

# 2. (Recommended) install Ollama + a model — one time
#    https://ollama.com/download  then:
ollama pull llama3.1
ollama serve            # usually starts automatically after install

# 3. Start the app
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
#   …or double-click run.bat on Windows
```

Open **http://127.0.0.1:8000** in your browser. Use the top navigation to open
the **Task Delay Analyzer** or the **Task Planner**. In the planner, completed
tasks have an **Undo complete** button that restores them to the active list.

The status pill in the top-right shows whether local AI is available and which
models are installed. Use the **Model** dropdown to switch between installed
models (e.g. `llama3.1`, `qwen2.5`, `mistral`).

## How it works

```
Browser (static UI)
   │  paste / upload / audio
   ▼
FastAPI backend
   ├─ file_extractor.py   → text from .txt / .pdf / .docx
   ├─ transcriber.py      → Whisper (local) audio → text
   ├─ ai_organizer.py     → Ollama prompt → strict JSON (fallback parser)
   ├─ pdf_generator.py    → ReportLab → minimal clean PDF
   └─ database.py         → SQLite history (meetings.db)
```

| Endpoint | Purpose |
|---|---|
| `GET  /api/health` | Ollama status + installed models |
| `POST /api/extract` | Extract text from uploaded files |
| `POST /api/transcribe` | Transcribe an audio file locally |
| `POST /api/organise` | Raw text → structured meeting JSON |
| `POST /api/pdf` | Structured meeting JSON → PDF download |
| `GET/POST/DELETE /api/meetings` | Local history CRUD |
| `POST /api/analyze-delay` | Upload a task dataset and return delay analysis |
| `GET /delay` | Task Delay Analyzer page |
| `GET /tasks` | Task Planner page (with undo for completed tasks) |

## Project layout

```
backend/
  main.py           FastAPI app + routes
  models.py         Pydantic schemas
  ai_organizer.py   Ollama client + fallback parser
  file_extractor.py .txt / .pdf / .docx text extraction
  transcriber.py    Whisper audio transcription
  pdf_generator.py  ReportLab minimal PDF template
  database.py       SQLite history
static/
  index.html        Meeting notes UI
  delay.html        Task Delay Analyzer UI
  styles.css
  app.js
  delay.js
  theme.js
task-planner/
  index.html        Personal/team task planner with undo support
meetings.db         created on first run (history)
```

## Privacy

- No cloud APIs, no telemetry, no API keys.
- Ollama and Whisper both run on your machine.
- History lives in `meetings.db` in the project folder — delete it to clear everything.

## Troubleshooting

- **"Ollama offline — fallback active"** → install/start Ollama and run `ollama pull llama3.1`.
- **Audio transcription fails** → install `ffmpeg` and add it to PATH, or upload `.wav`; or paste the transcript as text.
- **Slow transcription** → choose the `tiny` or `base` Whisper model in the Audio tab.
- **Port in use** → change `--port 8000` to another port.
