# to-do_list

# 📊 Task Analyzer & Manager

A single-file web app that **analyzes task completion history** and **manages active tasks** — all in the browser, with no backend.

> **Note:** This document is preserved from the repository's original `main` branch. It describes the earlier single-file concept. The combined application on `main` now uses the FastAPI + browser app documented in the root `README.md`.

## Features

### 📊 Analyzer tab
- Upload an Excel file of historical tasks
- 14-step gated pipeline:
  - Schema audit (auto-detects the column-shift bug at `TSK-02753`)
  - Business rule validation
  - Data cleaning + recomputation
  - EDA with bar charts
  - Leakage-safe feature engineering
  - Logistic regression delay prediction (in-browser)
  - Confusion matrix + error analysis
  - Deadline suggestion engine
  - Gate recheck table
  - Summary dashboard

### ✅ Task Manager tab
- Create / edit / complete / delete tasks
- Fields: name, due date, priority, category, notes, status, recurrence
- Views: **All · Today · Upcoming · Overdue · Completed**
- Filters: priority, category, live search
- **Recurring tasks** — completing creates the next occurrence
- **Rescheduling history** — old/new deadline + reason logged per task
- **Insights** — on-time rate, overdue count, avg delay, recurring completion
- **Import historical Excel** → all rows become `status = 'done'`
- **Export JSON** backup
- Persists in `localStorage`

## Tech stack

- Vanilla HTML / CSS / JavaScript — no framework
- [SheetJS](https://sheetjs.com/) for `.xlsx` parsing (loaded from CDN with fallback)
- Logistic regression implemented in vanilla JS
- `localStorage` for persistence

## Usage

1. Download `index.html`
2. Open it in Chrome / Edge / Firefox
3. **Analyzer tab** — drop your Excel file, run the pipeline
4. **Task Manager tab** — manage tasks, import history, track insights

No installation. No build step. No server.

## Deployment (GitHub Pages)

1. Push this repo to GitHub
2. Go to **Settings → Pages**
3. Source: **Deploy from branch** → `main` → `/ (root)`
4. Save — your app is live at  
   `https://<your-username>.github.io/<repo-name>/`

## Data integrity notes

- `completion_difference_days` is **always recomputed** from `(Actual Complete Date − Deadline).days`
- `allocated_lead_days` is recomputed from dates — never treated as an assignee
- Unnamed columns (`__EMPTY_*`) and duplicates (`Actual Complete Date`) are dropped on import
- Truncated category names are normalized via a lookup table (`Data Engineerin` → `Data Engineering`, etc.)
- Historical imports are flagged `isHistorical: true` and marked `done`

## Known limitations

- Single-user only (localStorage)
- Recurring tasks have no end date — they generate indefinitely until deleted
- Monthly recurrence uses 30-day intervals
- No assignee field (the source data's `allocated_lead` is a number of days, not a person)

## License

MIT (or whatever you prefer)
