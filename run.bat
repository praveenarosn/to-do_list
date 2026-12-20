@echo off
echo Starting MeetNote (local meeting notes organiser)...
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
pause
