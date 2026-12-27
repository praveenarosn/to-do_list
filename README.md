# to-do_list — Local Task & Meeting Workspace

A single repository containing the full local workspace:

- **MeetNote** — organise meeting notes, transcript files, or audio into clean PDF minutes with local AI.
- **Task Delay Analyzer** — upload an Excel/CSV task dataset and get the same analysis as the standalone model script.
- **Task Planner** — individual and work task lists with complete, remove, **Undo complete**, and admin-only “Add to work tasks”.
- **Light/dark theme** across the FastAPI web pages.

Everything runs locally. No cloud APIs, no telemetry, no API keys.

![stack](https://img.shields.io/badge/AI-Ollama%20(local)-2f5d8a) ![stack](https://img.shields.io/badge/PDF-ReportLab-2f5d8a) ![stack](https://img.shields.io/badge/UI-FastAPI%20%2B%20Vanilla%20JS-2f5d8a)

> The documentation from the repository's original `main` branch is preserved in
> [`docs/original-main-spec.md`](docs/original-main-spec.md). It describes the
> earlier single-file Task Analyzer & Manager concept.

## Features

### MeetNote

- Paste text, upload files (`.txt`, `.md`, `.pdf`, `.docx`), or drop audio (`.mp3`, `.wav`, `.m4a`, `.flac`, `.ogg`).
- Local AI structuring via [Ollama](https://ollama.com) — extracts title, date, attendees, executive summary, key discussion, decisions, action items (owner + due date), open questions, and next steps.
- Graceful fallback: if Ollama isn't running, a built-in extractive parser still produces usable structured notes and the UI clearly reports that AI was not used.
- Editable review screen — fix anything the AI got wrong before exporting.
- Minimal clean PDF — title block, section headings, action-item table, page numbers. Generated with ReportLab.
- Local audio transcription with OpenAI Whisper (`openai-whisper`, runs offline after the first model download).
- History library in a local SQLite file (`meetings.db`) — re-open and re-download any past meeting.

### Task Delay Analyzer

- Upload `.xlsx`, `.xls`, or `.csv` task data from the browser.
- Automatically falls back to the first worksheet if the requested sheet name is wrong.
- Trains and reports Scenario A planning-time models plus a leaky Scenario B comparison.
- Shows metrics, confusion matrices, feature importance, and a deadline suggestion.
- Same dataset processing as `task_delay_model.py`.

### Task Planner

- Separate **Individual** and **Work** task spaces with progress tracking.
- Add tasks with due date and time.
- Mark tasks complete, remove them, or undo completion.
- **Admin mode**: when Admin is on, an individual task can be added to Work Tasks with **“Add to work tasks”** (copy into the work list).
- Completed tasks include an **Undo complete** button that restores them to the active list and clears the completion timestamp.
- Tasks are saved in this browser's `localStorage`.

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
the **Task Delay Analyzer** or the **Task Planner**.

The status pill in the top-right shows whether local AI is available and which
models are installed. Use the **Model** dropdown to switch between installed
models (e.g. `llama3.1`, `qwen2.5`, `mistral`).

## Pages

| Page | Purpose |
|---|---|
| `/` | MeetNote — meeting notes organiser |
| `/delay` | Task Delay Analyzer |
| `/tasks` | Task Planner (individual/work tasks, undo, admin add-to-work) |

You can also open `task-planner/index.html` directly as a standalone browser app.

## How it works

```
Browser (static UI)
   ├─ paste / upload / audio → MeetNote
   ├─ dataset upload         → Task Delay Analyzer
   └─ task manager           → Task Planner
          ▼
FastAPI backend
   ├─ file_extractor.py   → text from .txt / .pdf / .docx
   ├─ transcriber.py      → Whisper (local) audio → text
   ├─ ai_organizer.py     → Ollama prompt → strict JSON (fallback parser)
   ├─ task_delay_service.py → dataset cleaning, modelling, suggestions
   ├─ pdf_generator.py    → ReportLab → minimal clean PDF
   └─ database.py         → SQLite history (meetings.db)
```

| Endpoint | Purpose |
|---|---|
| `GET  /api/health` | Ollama status + installed models |
| `GET  /api/models` | Installed Ollama models |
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
  main.py               FastAPI app + routes
  models.py             Pydantic schemas
  ai_organizer.py       Ollama client + fallback parser
  file_extractor.py     .txt / .pdf / .docx text extraction
  transcriber.py        Whisper audio transcription
  task_delay_service.py dataset analysis service
  pdf_generator.py      ReportLab minimal PDF template
  database.py           SQLite history
static/
  index.html            Meeting notes UI
  delay.html            Task Delay Analyzer UI
  styles.css            Shared theme styles
  theme.js              Light/dark theme toggle
  app.js                Meeting notes frontend
  delay.js              Delay analyzer dashboard
task-planner/
  index.html            Personal/team task planner with undo support
docs/
  original-main-spec.md Preserved original main-branch documentation
task_delay_model.py     Standalone CLI delay analyzer
meetings.db             created on first run (history)
```

## Privacy

- No cloud APIs, no telemetry, no API keys.
- Ollama and Whisper both run on your machine.
- Meeting history lives in `meetings.db` in the project folder — delete it to clear everything.
- Task Planner tasks are stored in the browser's `localStorage`.

## Troubleshooting

- **"Ollama offline — fallback active"** → install/start Ollama and run `ollama pull llama3.1`.
- **"Local AI was NOT used"** → Ollama is unreachable or has no installed model. The app reports this instead of hiding it.
- **Audio transcription fails** → install `ffmpeg` and add it to PATH, or upload `.wav`; or paste the transcript as text.
- **Slow transcription** → choose the `tiny` or `base` Whisper model in the Audio tab.
- **Wrong Excel sheet** → the analyzer retries the first worksheet when the requested sheet name is missing.
- **Port in use** → change `--port 8000` to another port.
