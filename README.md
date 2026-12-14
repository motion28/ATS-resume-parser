<img width="1375" height="817" alt="Screenshot 2026-10-08 at 9 59 32 PM" src="https://github.com/user-attachments/assets/d97e5d70-a7c0-41c0-a788-53a279b6a595" />
# ATS Resume Parser 

URL: https://ats-resume-parser-1.onrender.com

Upload a text-based PDF resume to see the contact information, skills, work
experience, and education a parser can extract. Compare structured results with
the raw text and review warnings for missing information.

## Features

- PDF upload with loading feedback and clear file or extraction errors.
- Structured contact details, skills, experience, projects, and education.
- Neutral missing-data labels and warnings for missing name, email, skills,
  experience, or education.
- Raw extracted text alongside the results for comparison with the original PDF.
- Responsive interface with keyboard focus states and plain-text rendering of
  resume content.
- Embedding-based job description matching (`POST /api/match`) with an overall
  coverage score plus matched and missing requirements lists.

## Stack and flow

**Frontend:** React, TypeScript, Vite.

**Backend:** Python, FastAPI, PyMuPDF, Groq, Gemini Embeddings, Pydantic.

```text
PDF upload → text extraction → AI extraction → Pydantic validation
           → structured results and parsing warnings

Parsed resume + job description → Groq requirement splitting
           → Gemini embeddings + cosine similarity → coverage score & lists
```

React sends the PDF as `FormData` to `POST /api/parse`. FastAPI validates the PDF,
PyMuPDF reads text from every page, and Groq converts that text into structured
JSON. Pydantic validates the returned data. React displays the results and
computes missing-information warnings from the validated fields.

After parsing, React can send `{ resume, job_description }` as JSON to
`POST /api/match`. FastAPI uses Groq with a strict schema to split the job
description into individual requirements, embeds the resume sections (excluding
contact PII) and each requirement in one batched Gemini request, scores each
requirement with cosine similarity, and returns `overall_score`, `threshold`,
`matched`, and `missing`.

The parse API returns `filename`, `text`, and `resume`. `GET /api/health` returns
`{"status":"ok"}` and works without Groq or Gemini keys.

## Run locally

Use **Python 3.12.14** and **Node.js 24.13.1** (the project's pinned deployment
versions), plus npm and a Groq API key. Start both terminals at the repository root.

```sh
git clone https://github.com/motion28/ATS-resume-parser.git
cd ATS-resume-parser
```

### Backend — terminal 1

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Create `backend/.env` from [backend/.env.example](backend/.env.example) if it does
not already exist. Replace the key placeholder privately on your machine:

```dotenv
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=openai/gpt-oss-120b
GEMINI_API_KEY=your_gemini_api_key_here
EMBEDDING_BASE_URL=
EMBEDDING_MODEL=gemini-embedding-001
MATCH_THRESHOLD=0.73
ALLOWED_ORIGINS=
```

`GROQ_MODEL` must support Groq's strict structured outputs. `GEMINI_API_KEY`
powers `POST /api/match` embeddings using Gemini's native `batchEmbedContents`
endpoint with asymmetric `RETRIEVAL_DOCUMENT` (resume chunks) and
`RETRIEVAL_QUERY` (job requirements) when `EMBEDDING_BASE_URL` is blank
(you can also set `EMBEDDING_API_KEY`, `EMBEDDING_BASE_URL`, and
`EMBEDDING_MODEL` to point at an OpenAI-compatible provider). `ALLOWED_ORIGINS`
adds comma-separated frontend origins when needed; local origins
`http://localhost:5173` and `http://127.0.0.1:5173` are already allowed.
`python-dotenv` loads `backend/.env`; process environment variables take
precedence.

Start the backend from `backend/`:

```sh
python -m uvicorn main:app --reload --port 8000
```

On Windows, activate with `.venv\Scripts\activate`. On subsequent runs, activate
the existing environment and start Uvicorn. Restart it after configuration changes.

### Frontend — terminal 2

```sh
cd frontend
npm ci
npm run dev
```

Open [localhost:5173](http://localhost:5173). The frontend defaults to the backend
at `http://localhost:8000`. For a different backend, create `frontend/.env.local`
using [frontend/.env.example](frontend/.env.example):

```dotenv
VITE_API_BASE_URL=https://your-backend.example.com
```

Restart Vite after editing its environment. This URL is embedded at build time,
so production changes require a new frontend build. **Never put a Groq or Gemini
key in a `VITE_` variable.** Local `.env` files are gitignored.

## Checks

From `frontend/`, type-check and build:

```sh
npm run build
```

From `backend/`, with the virtual environment active:

```sh
python check_backend.py
```

The backend checks use fictional PDFs and mocked provider responses. They cover
PDF validation, structured extraction, provider errors, model defaults, and CORS
without loading real credentials or making Groq requests.

With the backend running:

```sh
curl http://localhost:8000/api/health
```

Expect `{"status":"ok"}`. Interactive API documentation is at
[localhost:8000/docs](http://localhost:8000/docs).

## Evaluation

Matching quality and `MATCH_THRESHOLD` calibration (`0.73`) were validated
against an 8-role hand-labeled evaluation set ([eval/eval-cases.json](eval/eval-cases.json))
using [eval/run_eval.py](eval/run_eval.py). See the
[evaluation writeup](docs/evaluation.md) for the v1 vs. v2 comparison, threshold
sweep, and where cosine similarity agreed or sat close to disagreement with
human judgment.

## Limitations and data handling

- Text-based PDFs only. Scanned or image-only PDFs are unsupported; there is no OCR.
- Complex layouts can affect extracted text order, and AI extraction can make
  mistakes. Always compare results with the original resume.
- Warnings indicate missing extracted information. They are **not an ATS score**
  or a prediction of an employer's hiring system.
- **Extracted resume text and job descriptions are sent to Groq, and resume
  sections (skills, experience, education — without contact details) plus
  requirements are sent to Gemini for embeddings.** The original PDF is not sent
  to either provider. Note that free-tier Gemini inputs may be used by Google to
  improve products. Only upload or paste information you intend to share.
- The application does not intentionally persist resumes or use a database.
  FastAPI may temporarily spool larger uploads to disk; upload cleanup closes
  that temporary storage.

## Deployment

See the [Render deployment guide](docs/deployment.md) for the two free services,
commands, environment variables, and CORS setup. The free backend sleeps after
15 idle minutes and can take about a minute to wake; refresh or retry after startup.
