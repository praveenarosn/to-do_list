import json
import re
from datetime import datetime
from typing import Dict, Any, List
import requests
from backend.models import MeetingStructure, ActionItem

OLLAMA_DEFAULT = "http://127.0.0.1:11434"

# Section labels users commonly write, mapped to our canonical section names.
SECTION_KEYS = {
    "attendees": ["attendees", "attendee", "participants", "participant", "present", "people", "who"],
    "actions": ["action items", "action item", "action", "actions", "todo", "to-do", "to do",
                "todos", "tasks", "task", "next actions", "assignments"],
    "decisions": ["decisions", "decision", "decided", "agreed", "agreements", "conclusions", "conclusion", "outcomes"],
    "questions": ["open questions", "open question", "questions", "question", "risks", "risk",
                  "issues", "issue", "blockers", "blocker", "concerns", "concern", "parking lot"],
    "next_steps": ["next steps", "next step", "follow-ups", "follow ups", "follow ups",
                   "followup", "follow-up", "next"],
    "key_points": ["discussion", "discussions", "agenda", "key points", "key point", "topics",
                   "topic", "notes", "summary", "highlights"],
}

BULLET_RE = re.compile(r"^[\-\*\u2022\u00b7\d]+[\.\)\:\-]?\s*")
OWNER_TO_RE = re.compile(r"^@?([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)\s+(?:to|will|should|needs to|is going to)\s+(.+)$")
OWNER_COLON_RE = re.compile(r"^@?([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)?)\s*[:\-]\s+(.+)$")
DUE_RE = re.compile(
    r"\b(?:due|by|before|on|deadline[:\s])\s+"
    r"((?:mon|tue|wed|thu|fri|sat|sun)[a-z]*|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s*\d{1,2}|"
    r"today|tomorrow|next week|next month|end of (?:week|month|day)|eod|"
    r"\d{1,2}[/\-]\d{1,2}(?:[/\-]\d{2,4})?|\d{1,2}(?:st|nd|rd|th)?)",
    re.IGNORECASE,
)


def _clean(line: str) -> str:
    return BULLET_RE.sub("", line.strip()).strip()


def _classify_header(line: str):
    """Return (section, remainder) if the line is a section header, else None."""
    m = re.match(r"^([A-Za-z][A-Za-z &/\-]{0,32}?)\s*[:\-]\s*(.*)$", line)
    if not m:
        return None
    label = re.sub(r"\s+", " ", m.group(1).strip().lower())
    remainder = m.group(2).strip()
    for section, keys in SECTION_KEYS.items():
        if label in keys:
            return section, remainder
    return None


def _extract_due(text: str):
    m = DUE_RE.search(text)
    if m:
        return m.group(1).strip().title()
    return None


def _split_names(text: str) -> List[str]:
    parts = re.split(r"[,;/]| and ", text)
    return [p.strip(" .") for p in parts if p.strip(" .")]


def fallback_extractive_organize(raw_text: str, meeting_type: str = "general") -> MeetingStructure:
    """
    Deterministic parser used when Ollama is unavailable.
    Good enough to produce a clean, usable PDF from loosely structured notes.
    """
    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    today = datetime.now().strftime("%B %d, %Y")

    title = None
    summary_lines: List[str] = []
    key_points: List[str] = []
    decisions: List[str] = []
    action_items: List[ActionItem] = []
    open_questions: List[str] = []
    next_steps: List[str] = []
    attendees: List[str] = []

    def add_action(text: str, owner: str = "Unassigned"):
        due = _extract_due(text) or "TBD"
        task = text
        if owner != "Unassigned":
            task = re.sub(r"^@?" + re.escape(owner) + r"\s*[:\-]?\s*", "", text, flags=re.IGNORECASE)
        # strip a trailing due clause from the task for a cleaner table
        task = DUE_RE.sub("", task).strip(" ,.-")
        if task:
            action_items.append(ActionItem(task=task, owner=owner, due_date=due))

    def looks_like_action(text: str):
        m = OWNER_TO_RE.match(text)
        if m:
            return m.group(1), m.group(2)
        m = OWNER_COLON_RE.match(text)
        if m and len(m.group(2).split()) >= 2:
            return m.group(1), m.group(2)
        return None

    def add_item(section: str, text: str):
        nonlocal title
        text = text.strip(" .-")
        if not text:
            return

        # A leading short stand-alone line can serve as the title.
        if title is None and section == "summary" and len(text.split()) <= 9 and not text.endswith("."):
            title = text
            return

        # Move action-shaped statements into action items regardless of section.
        action = looks_like_action(text)
        if action and section in ("actions", "decisions", "key_points", "summary", "next_steps"):
            add_action(action[1], action[0])
            return
        if section == "actions":
            add_action(text)
            return

        if section == "attendees":
            # A sentence (not a comma/space separated name list) ends the attendee block.
            if not re.search(r"[,;]", text) and len(text.split()) > 3:
                key_points.append(text)
            else:
                for n in _split_names(text):
                    if n and n not in attendees:
                        attendees.append(n)
            return

        if section == "decisions":
            decisions.append(text)
        elif section == "questions":
            open_questions.append(text)
        elif section == "next_steps":
            next_steps.append(text)
        elif section == "key_points":
            key_points.append(text)
        else:  # summary
            (summary_lines if len(summary_lines) < 3 else key_points).append(text)

    current = "summary"
    for raw_line in lines:
        cleaned = _clean(raw_line)
        header = _classify_header(cleaned)
        if header:
            current, remainder = header
            if remainder:
                for part in re.split(r";", remainder):
                    add_item(current, _clean(part))
                # A header with inline content is usually a one-liner, so resume
                # general discussion for any following lines.
                if current == "attendees":
                    current = "key_points"
            continue
        add_item(current, cleaned)

    # Compose summary fallback from key points if nothing was collected.
    if not summary_lines:
        if key_points:
            summary_lines = key_points[:2]
        else:
            summary_lines = ["Meeting discussion and alignment on current priorities."]

    if not title:
        title = f"{meeting_type.capitalize()} Meeting — {today}"

    return MeetingStructure(
        title=title,
        date=today,
        attendees=attendees or ["All participants"],
        summary=" ".join(summary_lines),
        key_points=key_points or ["Primary agenda items discussed and reviewed."],
        decisions=decisions,
        action_items=action_items,
        open_questions=open_questions,
        next_steps=next_steps,
    )


def get_installed_ollama_models(ollama_url: str = OLLAMA_DEFAULT) -> List[str]:
    """Check if Ollama is running and fetch downloaded models."""
    try:
        resp = requests.get(f"{ollama_url.rstrip('/')}/api/tags", timeout=2.0)
        if resp.status_code == 200:
            data = resp.json()
            return [m.get("name") for m in data.get("models", []) if m.get("name")]
    except Exception:
        pass
    return []


def organize_with_ollama(
    raw_text: str,
    meeting_type: str = "general",
    model_name: str = "llama3.1",
    ollama_url: str = OLLAMA_DEFAULT,
):
    """Send raw notes to a local Ollama model and parse strictly-structured JSON.

    Returns (MeetingStructure, meta) where meta includes engine/model/error info so the
    API/UI can report what actually happened (no silent fallback).
    """
    prompt = f"""You are an expert executive assistant and minute-taker.
Analyse the following raw meeting notes or transcript and organise them into clean, professional meeting minutes.

Respond with ONLY valid JSON (no markdown fences, no commentary) matching this schema:
{{
  "title": "A crisp, professional meeting title",
  "date": "Extracted date, or today's date (e.g. December 7, 2026)",
  "attendees": ["Full Name", "Full Name"],
  "summary": "2-4 sentence executive summary of purpose and outcomes",
  "key_points": ["Discussion topic with context", "Another topic"],
  "decisions": ["A finalised decision"],
  "action_items": [
    {{"task": "Concrete task", "owner": "Person or team or Unassigned", "due_date": "Date/timeline or TBD"}}
  ],
  "open_questions": ["Unresolved question, risk, or blocker"],
  "next_steps": ["Upcoming milestone or next meeting"]
}}

Meeting type: {meeting_type}

Raw notes:
"""
    prompt += '\"\"\"\n' + raw_text + '\n\"\"\"\n\n'
    prompt += """Rules:
1. Output valid JSON only. No backticks, no explanation.
2. Put every concrete commitment/assignment in action_items with an owner and due date where possible.
3. If a field has no content, use an empty array or an empty string. Do not invent facts.
4. Keep the summary specific to the notes (not generic).
"""

    def _fallback(reason: str):
        structured = fallback_extractive_organize(raw_text, meeting_type)
        return structured, {"engine": "fallback", "model": model_name, "error": reason}

    try:
        response = requests.post(
            f"{ollama_url.rstrip('/')}/api/generate",
            json={
                "model": model_name,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0.2},
            },
            timeout=180.0,
        )

        if response.status_code != 200:
            detail = ""
            try:
                err = response.json()
                detail = err.get("error") or str(err)
            except Exception:
                detail = (response.text or "").strip()[:300]
            msg = f"Ollama HTTP {response.status_code}" + (f": {detail}" if detail else "")
            return _fallback(msg)

        payload = response.json()
        raw_response_text = (payload.get("response") or "").strip()
        if not raw_response_text:
            return _fallback("Ollama returned an empty response.")

        # Strip code fences if model included them
        raw_response_text = re.sub(r"^`(?:json)?\s*", "", raw_response_text, flags=re.IGNORECASE)
        raw_response_text = re.sub(r"\s*`$", "", raw_response_text).strip()

        # If there's extra text, try to extract the JSON object
        if not raw_response_text.startswith("{"):
            m = re.search(r"\{.*\}", raw_response_text, flags=re.DOTALL)
            if m:
                raw_response_text = m.group(0)

        parsed = json.loads(raw_response_text)

        action_items: List[ActionItem] = []
        for item in parsed.get("action_items", []):
            if isinstance(item, dict):
                task = str(item.get("task", "")).strip()
                if not task:
                    continue
                action_items.append(
                    ActionItem(
                        task=task,
                        owner=str(item.get("owner", "Unassigned")).strip() or "Unassigned",
                        due_date=str(item.get("due_date", "TBD")).strip() or "TBD",
                    )
                )
            elif isinstance(item, str) and item.strip():
                action_items.append(ActionItem(task=item.strip()))

        def as_list(value):
            if isinstance(value, list):
                return [str(v).strip() for v in value if str(v).strip()]
            if isinstance(value, str) and value.strip():
                return [value.strip()]
            return []

        structured = MeetingStructure(
            title=str(parsed.get("title") or f"{meeting_type.capitalize()} Meeting").strip(),
            date=str(parsed.get("date") or datetime.now().strftime("%B %d, %Y")).strip(),
            attendees=as_list(parsed.get("attendees")),
            summary=str(parsed.get("summary", "")).strip(),
            key_points=as_list(parsed.get("key_points")),
            decisions=as_list(parsed.get("decisions")),
            action_items=action_items,
            open_questions=as_list(parsed.get("open_questions")),
            next_steps=as_list(parsed.get("next_steps")),
        )
        return structured, {"engine": "ollama", "model": model_name, "error": None}

    except Exception as e:
        print(f"[ai_organizer] Ollama call failed: {e}. Using fallback parser.")
        return _fallback(str(e))
