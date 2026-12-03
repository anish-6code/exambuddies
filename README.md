# ExamBuddies

An AI study partner: upload your slides and textbooks, and ExamBuddies summarizes them,
finds the exact pages for your exam topics, explains them, quizzes you, and shows how ready you are.

> Status: Day 2 of a 3-day build sprint (see `ExamBuddies_3Day_Sprint_Plan.pdf`).

## Features so far

### Summarizer (Day 1)
- Upload `.pptx` or `.pdf` files (text is extracted from slides, tables, speaker notes and pages)
- AI summary with your choice of:
  - **length** (50-3000 words, with an automatic re-write if the length is far off)
  - **style**: bullet notes, simple explanation, story-style, or exam answer
  - **exam marks**: 2, 5 or 10-mark answer format
- Long decks are condensed in batches first so details aren't lost
- Same file + same options are served from a cache (no extra AI cost)

### Exams, topic finder and explanations (Day 2)
- Create an exam and paste your syllabus: `Unit 2: ER model, keys` lines are split into units and topics
- Upload your textbook PDF; ExamBuddies reads its **index**:
  1. PDF bookmarks, when the file has them (exact pages)
  2. otherwise the printed **Contents** page (plain-text parser, with AI as a fallback for messy layouts)
- Works out the **page offset** (printed page 45 is often PDF page 61) from page labels,
  printed page numbers, or by finding headings near their listed page
- Matches each topic to the most specific section:
  1. exact heading match (free)
  2. AI matching against the contents (one call per book)
  3. keyword search (BM25) over the pages when the index can't place it
- Review screen: every topic shows its pages and a confidence badge; confirm or change the pages.
  Confirmed pages are never overwritten by a re-run.
- Study page: explanations at Quick / Standard / Deep depth, **streamed** as they are written,
  with **(p. 112)** citations that open that page of your book. Saved, so reopening is instant.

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

> No database migrations yet: if you pulled new code and the server errors about a missing
> column, delete `backend/exambuddies.db` and restart (you will need to re-upload files).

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

The tests build small fake textbooks (with and without bookmarks, with front matter and printed
page numbers) and replace the AI with canned answers, so they run without an API key.

## API

| Method | Path | What it does |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/documents` | Upload a file (`file`, `doc_type`, optional `exam_id`) |
| GET | `/documents` / `/documents/{id}` | List uploads / one upload |
| GET | `/documents/{id}/text` | Extracted text per slide/page |
| POST | `/documents/{id}/summary` | Summarize: `{"words": 300, "style": "exam", "marks": 10}` |
| GET | `/summaries` | Saved summaries |
| POST/GET | `/exams`, `/exams/{id}` | Create / list / view an exam (with topics and books) |
| POST | `/exams/{id}/topics` | Add topics from pasted text |
| DELETE | `/exams/{id}`, `/topics/{id}` | Delete an exam or topic |
| GET | `/documents/{id}/toc` | The book's sections with real PDF page ranges |
| POST | `/exams/{id}/map-topics` | Find every topic in the exam's books (`?rebuild=true` to redo) |
| GET | `/exams/{id}/mappings` | Topic -> pages table |
| PUT | `/topics/{id}/mapping` | Fix or confirm pages (printed page numbers) |
| GET | `/topics/{id}/study` | Topic, pages and the saved explanation |
| GET | `/topics/{id}/explanation` | Streamed explanation (`?depth=quick|standard|deep&fresh=true`) |
| GET | `/documents/{id}/page?printed=12` | Text of one book page |

## Roadmap

- **Day 3:** focus timer, recall quiz with AI grading, readiness meter, deploy
