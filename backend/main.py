"""
Local Meeting Notes Organizer + Task Delay Analyzer backend.
Serves the static frontend and exposes APIs.
"""
import io
from pathlib import Path
from typing import Optional, List

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend import database
from backend.models import OrganizeRequest, MeetingStructure, PDFExportRequest
from backend.ai_organizer import organize_with_ollama, get_installed_ollama_models, fallback_extractive_organize
from backend.file_extractor import extract_text_from_file
from backend.pdf_generator import generate_pdf
from backend.task_delay_service import load_data_from_bytes, analyze_dataset

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Meeting Notes Organizer (Local)", version="1.0.0")

database.init_db()

# -------------------- API --------------------

@app.get("/api/health")
def health():
    models = get_installed_ollama_models()
    return {
        "status": "ok",
        "ollama_available": len(models) > 0,
        "models": models,
    }

@app.get("/api/models")
def models():
    return {"models": get_installed_ollama_models()}

@app.post("/api/analyze-delay")
async def analyze_delay(
    file: UploadFile = File(...),
    sheet: str = Form("Table 1"),
    test_size: float = Form(0.2),
):
    """Upload a task dataset (.xlsx/.xls/.csv) and return delay analysis results."""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    filename = file.filename or "upload.xlsx"

    df = None
    read_error = None
    try:
        df = load_data_from_bytes(content, filename, sheet=sheet)
    except Exception as e:
        read_error = e
        suffix = Path(filename).suffix.lower()
        if suffix in {".xlsx", ".xls"}:
            try:
                import pandas as _pd
                df = _pd.read_excel(io.BytesIO(content), sheet_name=0)
            except Exception as e2:
                read_error = e2
                df = None
    if df is None:
        raise HTTPException(status_code=400, detail=f"Could not read file: {read_error}")

    try:
        ts = float(test_size)
        if not (0.1 <= ts <= 0.5):
            ts = 0.2
    except Exception:
        ts = 0.2

    try:
        result = analyze_dataset(df, test_size=ts)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Analysis failed: {e}")
    result.setdefault("meta", {})
    result["meta"]["filename"] = filename
    result["meta"]["sheet"] = sheet
    return result

@app.post("/api/organise")
async def organise(req: OrganizeRequest):
    text = (req.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="No notes provided.")

    ollama_url = (req.ollama_url or "http://127.0.0.1:11434").rstrip("/")
    models = get_installed_ollama_models(ollama_url)
    requested_model = (req.model_name or "").strip()
    model_name = requested_model or (models[0] if models else "llama3.1")

    # If Ollama isn't reachable / has no installed models and the user didn't pick a specific
    # model, skip the failing AI call and return a clear, actionable message.
    if not models and not requested_model:
        structured = fallback_extractive_organize(text, req.meeting_type)
        result = structured.model_dump()
        result["_engine"] = "fallback"
        result["_model"] = model_name
        result["_error"] = "Ollama is not running or no local model is installed. Start Ollama and run: ollama pull llama3.1"
        result["_ollama_available"] = False
        result["_installed_models"] = []
        return result

    structured, meta = organize_with_ollama(
        text,
        meeting_type=req.meeting_type,
        model_name=model_name,
        ollama_url=ollama_url,
    )
    result = structured.model_dump()
    # Trust the actual outcome from the organizer (not just "models exist").
    result["_engine"] = meta.get("engine", "fallback")
    result["_model"] = meta.get("model", model_name)
    result["_error"] = meta.get("error")
    result["_ollama_available"] = len(models) > 0
    result["_installed_models"] = models
    return result

@app.post("/api/extract")
async def extract(files: List[UploadFile] = File(...)):
    """Extract text from uploaded files and return combined text."""
    if not files:
        raise HTTPException(status_code=400, detail="No files uploaded.")
    texts = []
    for f in files:
        content = await f.read()
        try:
            txt = extract_text_from_file(f.filename, content)
            if txt.strip():
                texts.append(f"### {f.filename}\n{txt.strip()}")
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Could not read {f.filename}: {e}")
    combined = "\n\n".join(texts)
    if not combined.strip():
        raise HTTPException(status_code=400, detail="Could not extract any text from the uploaded files.")
    return {"text": combined}

@app.post("/api/transcribe")
async def transcribe(file: UploadFile = File(...), model_size: str = Form("base")):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty audio file.")
    try:
        from backend.transcriber import transcribe_audio
        text = transcribe_audio(file.filename, content, model_size=model_size)
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    if not text.strip():
        raise HTTPException(status_code=400, detail="No speech detected in the audio.")
    return {"text": text}

@app.post("/api/pdf")
async def pdf(req: PDFExportRequest):
    try:
        data = generate_pdf(req.meeting_data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {e}")
    safe_title = "".join(c for c in (req.meeting_data.title or "meeting-notes") if c.isalnum() or c in " -_").strip() or "meeting-notes"
    filename = f"{safe_title.replace(' ', '_')}.pdf"
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

@app.post("/api/meetings")
async def create_meeting(payload: dict):
    md = payload.get("meeting_data", {})
    raw = payload.get("raw_input", "")
    try:
        meeting = MeetingStructure(**md)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid meeting data: {e}")
    meeting_id = database.save_meeting(
        title=meeting.title,
        date=meeting.date,
        attendees=", ".join(meeting.attendees),
        meeting_type=payload.get("meeting_type", "general"),
        raw_input=raw,
        structured_data=meeting.model_dump(),
    )
    return {"id": meeting_id}

@app.get("/api/meetings")
def list_meetings():
    return {"meetings": database.get_meetings()}

@app.get("/api/meetings/{meeting_id}")
def get_meeting(meeting_id: int):
    m = database.get_meeting(meeting_id)
    if not m:
        raise HTTPException(status_code=404, detail="Meeting not found.")
    return m

@app.delete("/api/meetings/{meeting_id}")
def delete_meeting(meeting_id: int):
    if not database.get_meeting(meeting_id):
        raise HTTPException(status_code=404, detail="Meeting not found.")
    database.delete_meeting(meeting_id)
    return {"deleted": True}

# -------------------- Static frontend --------------------

@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/delay")
def delay_page():
    return FileResponse(STATIC_DIR / "delay.html")

@app.get("/tasks")
def tasks_page():
    return FileResponse(BASE_DIR / "task-planner" / "index.html")

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
