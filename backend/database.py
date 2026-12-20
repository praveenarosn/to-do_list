import sqlite3
import json
from datetime import datetime
from typing import List, Optional, Dict, Any
from pathlib import Path

DB_PATH = Path("meetings.db")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS meetings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        date TEXT,
        attendees TEXT,
        meeting_type TEXT DEFAULT 'general',
        raw_input TEXT,
        structured_data TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    conn.commit()
    conn.close()

def save_meeting(title: str, date: str, attendees: str, meeting_type: str, raw_input: str, structured_data: dict) -> int:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO meetings (title, date, attendees, meeting_type, raw_input, structured_data)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (title, date, attendees, meeting_type, raw_input, json.dumps(structured_data)))
    meeting_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return meeting_id

def update_meeting(meeting_id: int, title: str, date: str, attendees: str, structured_data: dict):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE meetings 
        SET title = ?, date = ?, attendees = ?, structured_data = ?
        WHERE id = ?
    """, (title, date, attendees, json.dumps(structured_data), meeting_id))
    conn.commit()
    conn.close()

def get_meetings() -> List[Dict[str, Any]]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT id, title, date, attendees, meeting_type, created_at FROM meetings ORDER BY id DESC")
    rows = cursor.fetchall()
    meetings = [dict(row) for row in rows]
    conn.close()
    return meetings

def get_meeting(meeting_id: int) -> Optional[Dict[str, Any]]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,))
    row = cursor.fetchone()
    conn.close()
    if not row:
        return None
    data = dict(row)
    data["structured_data"] = json.loads(data["structured_data"])
    return data

def delete_meeting(meeting_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))
    conn.commit()
    conn.close()
