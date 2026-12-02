# ExamBuddies

An AI study partner: upload your slides and textbooks, and ExamBuddies summarizes them,
finds the exact pages for your exam topics, explains them, quizzes you, and shows how ready you are.

> Status: Day 1 of a 3-day build sprint (see `ExamBuddies_3Day_Sprint_Plan.pdf`).

## Features so far

- Upload `.pptx` or `.pdf` files (text is extracted from slides, tables, speaker notes and pages)
- AI summary with your choice of:
  - **length** (50-3000 words, with an automatic re-write if the length is far off)
  - **style**: bullet notes, simple explanation, story-style, or exam answer
  - **exam marks**: 2, 5 or 10-mark answer format
- Long decks are condensed in batches first so details aren't lost
- Same file + same options are served from a cache (no extra AI cost)

## Project layout

```
backend/    FastAPI API (Python) - parsing, AI, database
frontend/   Next.js web app (TypeScript + Tailwind)
samples/    your test PPTs/books (git-ignored)
uploads/    uploaded files (git-ignored)
```

## Run it locally (Windows PowerShell)

You need Python 3.11+, Node.js 20+ and an Anthropic API key.

### 1. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env      # then open .env and paste your ANTHROPIC_API_KEY
.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

### 2. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000

### Tests

```powershell
cd backend
.venv\Scripts\python -m pytest -q
```

## API (Day 1)

| Method | Path | What it does |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/documents` | Upload a file (`file`, `doc_type`, optional `exam_id`) |
| GET | `/documents` | List uploads |
| GET | `/documents/{id}` | One upload |
| GET | `/documents/{id}/text` | Extracted text per slide/page |
| POST | `/documents/{id}/summary` | Summarize: `{"words": 300, "style": "exam", "marks": 10}` |
| GET | `/summaries` | Saved summaries |

## Roadmap

- **Day 2:** exams and topics, read the book's index, match topics to pages, explanations with page citations
- **Day 3:** focus timer, recall quiz with AI grading, readiness meter, deploy
