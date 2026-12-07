# ExamBuddies

An AI study partner: upload your slides and textbooks, and ExamBuddies summarizes them,
finds the exact pages for your exam topics, explains them, quizzes you, and shows how ready you are.

> Status: all three days of the build sprint are done (see `ExamBuddies_3Day_Sprint_Plan.pdf`).

## Features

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

### Focus timer, recall checks and readiness (Day 3)
- **Focus timer** on every study page: 25, 50 or 90 minutes, or a 2-hour block. The countdown shows
  in the browser tab, survives pausing, and logs your focused minutes for the topic.
- When a block ends (or you press **Quiz me**), a **recall check** starts: 3 conceptual questions and
  2 multiple-choice questions written from the topic's own book pages, never repeating earlier ones.
  - Multiple-choice answers are checked instantly
  - Written answers are graded by AI from 0 to 10 against a model answer and its key points, with
    "you got" / "you missed" feedback and a **Review p. N** link to the page that answers it
- **Readiness meter**, like a usage bar that fills up as you prepare:
  - per topic: 60% recall score (latest answers) + 20% explanation read + 20% focused time (25 min = full)
  - a topic is **done** at 70% recall and **weak** below 50%
  - per unit and for the whole exam, with weak topics and a **Study next** suggestion
- **Home dashboard**: every exam, soonest first, with days left, readiness and the next topic to study

### Local RAG summarizer (built from scratch, no API key)
A retrieval-augmented summarizer written by us in Python + NumPy. It runs entirely on your own
computer: no AI service, no pretrained model, nothing leaves your machine. Open **RAG (local)** in the app.

| Step | What we built | Where |
|---|---|---|
| Read | Pages are split into sentences (wrapped lines joined, bullets and headings kept apart) and ~90-word passages that never cross a page | `backend/app/rag/text.py` |
| Train | A **word2vec skip-gram neural network with negative sampling**, trained by mini-batch gradient descent on *your* document. The UI shows the falling training loss and lets you look up which words the model learned are related | `rag/word2vec.py` |
| Embed | Sentence and passage vectors with **SIF** weighting (rare words count more, the shared "grammar" direction is removed) | `rag/encoder.py` |
| Index | A **vector store**: exact search for small documents, an **IVF index** (our own k-means++ clustering) for big books; saved to `backend/rag_store/` | `rag/store.py` |
| Retrieve | **Hybrid search**: vector similarity + **BM25** keywords, merged by **reciprocal rank fusion**; a light stemmer matches "normalization" with "normal forms" | `rag/retrieve.py` |
| Summarize | **Extractive**: each sentence is scored by relevance, **TextRank** centrality and its passage's rank; **MMR** picks sentences without repeating itself; every point cites its page. With no topic, the document is cut into sections where the subject changes (TextTiling-style) and each section is summarized in order | `rag/summarize.py` |

| Explain | Our own **explainer** turns the retrieved notes into a lesson: each sentence gets a job (definition, type, example, reason, problem, step, comparison) from patterns plus a **softmax classifier trained on the document's own rule-labelled sentences** (weak supervision); a glossary is extracted; sentences are simplified; the lesson is laid out as *In one line → Why it matters → How it works → Types → Key terms → Problems → Example → Don't mix up → Memory hook (acronyms like ACID) → Related topics*, followed by a **quiz** whose wrong answers are the document's most similar terms | `rag/roles.py`, `rag/explain.py` |

It never writes facts of its own: every line comes from your document and shows the page it came
from. It rephrases and organises, rather than writing free text the way a large language model does.
Training takes a few seconds per document and happens once.

## Project layout

```
backend/    FastAPI API (Python) - parsing, AI, database
frontend/   Next.js web app (TypeScript + Tailwind)
samples/    your test PPTs/books (git-ignored)
```

Uploaded files are not kept. Only their extracted text (and a PDF's bookmarks and page labels) is
stored, in the database, so the app also runs on hosts whose disks are wiped on restart.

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

They use a temporary SQLite file. To run them against Postgres instead, point `TEST_DATABASE_URL`
at an **empty test database** (its tables are dropped first, so never use your real one):

```powershell
$env:TEST_DATABASE_URL = "postgresql://USER:PASSWORD@HOST/exambuddies_test"
.venv\Scripts\python -m pytest -q
```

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
| POST | `/topics/{id}/sessions` | Start a focus block `{"planned_minutes": 25}` |
| POST | `/sessions/{id}/end` | End it `{"focused_minutes": 24}` |
| POST | `/topics/{id}/quiz` | New recall questions `{"concept": 3, "mcq": 2}` (answers hidden) |
| POST | `/questions/{id}/answer` | Grade an answer `{"answer": "..."}` (MCQ: the option's index) |
| GET | `/exams/{id}/progress` | Readiness per topic, unit and exam; weak topics; next topic |
| GET | `/dashboard` | All exams with days left and readiness |
| GET | `/rag/documents` | Documents with their local RAG index status |
| POST | `/rag/documents/{id}/index` | Train word2vec and build the vector index (`?rebuild=true` to retrain) |
| POST | `/rag/documents/{id}/summary` | Local summary `{"query": "Normalization", "words": 250, "style": "bullets"}` (no query = whole document) |
| POST | `/rag/documents/{id}/explain` | Local lesson + quiz `{"topic": "Transactions", "depth": "quick|standard|deep"}` |
| POST | `/rag/documents/{id}/search` | Hybrid search `{"query": "B+ tree", "k": 6}` |
| GET | `/rag/documents/{id}/similar?word=deadlock` | Words the model learned are related |

## Deploy

Everything runs on free plans: the database on Neon, the API on Render and the web app on Vercel.
Each needs your own account.

### Database on Neon
1. At neon.tech, create a project (Postgres 17, the region closest to you).
2. Copy the **connection string** from the dashboard. It looks like
   `postgresql://USER:PASSWORD@ep-xxxx.REGION.aws.neon.tech/neondb?sslmode=require`.
   Keep it secret: it contains the password. The app creates its tables on first start.

The free plan's 0.5 GB holds the text of many books (a 500-page textbook is a few MB).

### API on Render
1. In Render, choose **New > Blueprint** and pick this repository. It reads `render.yaml`.
2. Set `ANTHROPIC_API_KEY`, set `DATABASE_URL` to the Neon connection string, and set
   `FRONTEND_ORIGIN` to your Vercel URL
   (comma-separate several URLs, e.g. `https://exambuddies.vercel.app,http://localhost:3000`).
3. The free server sleeps after about 15 idle minutes, so the next visit takes about a minute.
   Your data is safe in Neon.

### Web app on Vercel
1. Import the repository and set **Root Directory** to `frontend`.
2. Add the environment variable `NEXT_PUBLIC_API_URL` = your Render URL
   (e.g. `https://exambuddies-api.onrender.com`), then deploy.

## Ideas for later

- Spaced repetition: bring weak topics back after 1, 3 and 7 days
- Past-paper mode: generate questions in the style of uploaded past papers
- Scanned (image-only) textbooks via OCR
- Accounts, so several students can use one deployment
