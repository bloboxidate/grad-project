# PoliSync

A full-stack governance, risk, and compliance (GRC) web application built as a graduation project. It helps a security team:

- Upload and manage policy documents.
- Run automated **policy gap analysis** against frameworks (PCI DSS, ISO 27001, NIST CSF, SOC 2) using a local fine-tuned LLM served by **LM Studio**.
- Run **Egyptian legal compliance analysis** against a fixed set of six Egyptian legal/regulatory texts.
- Let admins and employees ask questions about policies through a **RAG-backed chatbot**.
- Generate quizzes from policies and track employee progress on a **gamified** leaderboard.
- Produce branded PDF compliance/audit reports with a cover page, donut chart, and running footer.

> Architecture details live in [`ARCHITECTURE.md`](./ARCHITECTURE.md). This file is install + run only.

## Stack

| Layer | Tech |
|-------|------|
| Frontend | React 18, Vite 5, TypeScript, Tailwind CSS, React Router, Recharts |
| Backend | FastAPI, SQLAlchemy 2, SQLite (default), JWT auth, Alembic migrations |
| AI | LM Studio (OpenAI-compatible local server) for chat, gap analysis, Egyptian-legal analysis, audit-report enhancement, and embeddings; optional remote OpenAI-compatible "GRC" model for the analyzers |
| PDF | ReportLab |
| Tests | pytest + pytest-asyncio |

---

## Prerequisites

- **Python 3.11+** with `pip`.
- **Node.js 18+** with `npm`.
- **LM Studio** running on `http://127.0.0.1:1234` with at least one chat model loaded. For the chatbot RAG also load an embedding model (e.g. `nomic-ai/nomic-embed-text-v1.5`).

---

## Quick start

### 1. Backend (FastAPI)

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt

# First time only — copy the template, then edit JWT_SECRET_KEY and any LM Studio overrides
cp .env.example .env

# Initialize the database. Pick ONE of:
alembic upgrade head                    # recommended for a fresh DB
# alembic stamp head                    # or: you already ran the app once and have db.sqlite3

# Seed the first admin user (one-time). You'll be prompted for a password.
python scripts/create_admin.py --email admin@example.com --name "Site Admin"

# Run the API
uvicorn main:app --reload
```

You should see `INFO: Uvicorn running on http://127.0.0.1:8000`. Keep this terminal open — the admin login OTP is printed here on every login attempt.

> **First-run shortcut:** If you skip `alembic upgrade head`, the app will still start — `init_db()` creates the schema in-place at startup as a legacy fallback. Alembic is preferred because it's how future schema changes will be shipped.

### 2. Frontend (React / Vite)

In a new terminal at the repo root:

```bash
npm install

# Optional: override the backend URL
cp .env.example .env.local

npm run dev
```

You should see `VITE … ready` and the app available at <http://localhost:3000>.

### 3. Verify

| Check | URL |
|---|---|
| Backend liveness | <http://localhost:8000/api/health> → `{"status":"ok"}` |
| LM Studio sanity | <http://localhost:8000/api/test-lm-studio> (lists the models LM Studio currently exposes) |
| Swagger docs (OTP-protected) | <http://localhost:8000/docs> |
| Frontend | <http://localhost:3000> |

### 4. Logging in for the first time

- Log in as the admin you seeded in step 1.
- The backend prints a **6-digit OTP** to its terminal; enter it in the UI to finish login.
- Each admin login gets its own OTP tied to that session, so concurrent logins won't clobber each other.
- Employees can self-register via Swagger (`POST /api/auth/register`) — the role is forced to `"employee"`.
- Login and OTP endpoints are rate-limited to **10 requests / 60 s / IP**.

---

## Environment variables

Full list lives in `backend/.env.example`. The most important ones:

| Variable | Purpose | Default |
|---|---|---|
| `APP_ENV` | `development` or `production`; enables strict JWT-secret checks. | `development` |
| `JWT_SECRET_KEY` | Signs JWTs. **Required in production, must be ≥ 32 chars and not a placeholder.** | random per process (warning logged; tokens invalidate on restart) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT lifetime. Also drives the session-expiry banner on the frontend. | 60 |
| `CORS_ALLOWED_ORIGINS` | Comma-separated allowed origins. | `http://localhost:3000,http://127.0.0.1:3000` |
| `DATABASE_URL` | SQLAlchemy URL. | `sqlite:///./backend/db.sqlite3` |
| `MAX_UPLOAD_SIZE_MB` | Upload size cap enforced on every file endpoint. | `15` |
| `LM_STUDIO_BASE_URL` | LM Studio root. | `http://127.0.0.1:1234` |
| `LM_STUDIO_MODEL` | Primary local model slug (shown in the UI as **lama 3.1**). | `lama 3.1 8b trained on dataset v3` |
| `LM_STUDIO_GAP_VALIDATION_MODEL` | Second local model used for dual-validation and as the **foundation sec** choice in the single-pass picker. | `foundation sec 8b trained on dataset v4` |
| `LM_STUDIO_EMBEDDING_MODEL` | Embedding model for the chatbot's RAG index. | `nomic-ai/nomic-embed-text-v1.5` |
| `POLICY_GAP_DUAL_VALIDATION_ENABLED` | Server default for the dual-validation toggle. | `0` |
| `POLICY_CHAT_RAG_ENABLED` | Enable the chatbot's vector RAG. | `1` |
| `POLICY_CHAT_RAG_TOP_K` / `POLICY_CHAT_RAG_CHUNK_SIZE` / `POLICY_CHAT_RAG_CHUNK_OVERLAP` | Tune the RAG retriever. | see `.env.example` |
| `POLICY_STORAGE_ROOT` | Where uploaded policies are stored on disk. | `storage/policies` |
| `GRC_MODEL_BASE_URL` / `GRC_MODEL_NAME` / `GRC_MODEL_API_KEY` | Optional remote OpenAI-compatible model for the analyzers' "GRC" route. | unset (disabled) |

---

## How the AI pieces fit together

| Feature | How the model gets the text |
|---|---|
| Policy Gap Analyzer | Uploaded/stored document is text-extracted (`policy_gap.extract_text_from_content`) and the **full extracted text** is fed into the prompt. Prompt blocks (Compliant checklist, evidence rule, severity, recommendations, truncation) come from `backend/prompt_blocks.py`. No chunking, no RAG. |
| Egyptian Legal Analyzer | Same text-extraction pipeline and shared prompt blocks; dedicated system/user prompt against the six fixed Egyptian legal sources. No RAG. |
| Policy Chatbot (admin + employee) | Vector RAG in `policy_chat_rag.py`: on policy upload the document is chunked + embedded via LM Studio's `/v1/embeddings` and stored in `policy_rag_chunks`. On every chat turn the top-K relevant chunks are merged into the prompt with citations returned to the UI. |
| Audit PDF | Hybrid template + optional AI-enhancement pass; the deterministic template is always available as a fallback. Rendered with a PoliSync-branded cover, donut chart, and running footer. |

The analyzers intentionally bypass RAG — they need the whole document in-context to audit it end-to-end. See [`ARCHITECTURE.md`](./ARCHITECTURE.md) for the full design.

---

## Development scripts

```bash
# Frontend
npm run dev        # vite dev server on :3000
npm run build      # tsc + vite build → dist/
npm run preview    # preview the production build

# Backend
cd backend
uvicorn main:app --reload        # dev server
pytest                           # run unit tests (audit_report coverage)
alembic upgrade head             # apply the latest migration
alembic revision --autogenerate -m "describe change"   # after editing models.py
```

---

## Storage

- `backend/db.sqlite3` — SQLite database (users, policies, acknowledgements, analyzed documents, RAG chunks, gamification).
- `backend/storage/policies/{policy_id}/` — original uploaded policy files.

---

## Troubleshooting

**`ImportError: email-validator is not installed`** — old checkout. Run `pip install -r backend/requirements.txt` again.

**`ECONNREFUSED` / proxy error from the frontend** — backend isn't running or isn't on port 8000. Verify with `curl http://localhost:8000/api/health`.

**Backend port already in use** — kill the stale process or run `uvicorn main:app --reload --port 8010` and update `vite.config.ts`. Vite (3000) auto-bumps to the next free port.

**`413 Request entity too large`** — the upload exceeded `MAX_UPLOAD_SIZE_MB` (15 MB default) or the file's extension / MIME type isn't allowed (PDF, DOCX, TXT only). Raise the env var or convert the file.

**`Refusing to start: APP_ENV=production but JWT_SECRET_KEY is not set`** — the boot-time strict check tripped. Set a long random `JWT_SECRET_KEY` (≥ 32 chars, not `changeme` / `secret` / `password`) in `backend/.env` or your process environment.

**`Too many attempts. Please wait a moment and try again.`** — login / OTP rate limit (10 req / min / IP). Wait a minute.

**Alembic complains about a "target database is not up to date"** — your DB was created by `init_db()` before migrations landed. Run `alembic stamp head` once to mark it as current, then future `alembic upgrade head` calls will work normally.

**Lost the admin password** — re-run the seed script with `--update-existing`:

```bash
python backend/scripts/create_admin.py --email admin@example.com --update-existing
```

**Chatbot says "Cannot connect to backend server"** — start the backend (see step 1 above) and confirm `http://localhost:8000/api/health` responds.

**Frontend build fails with a tsc error after pulling** — run `npm install` to pick up any new types, then `npm run build`.

---

## Security notes

- `APP_ENV=production` + `JWT_SECRET_KEY` ≥ 32 chars is enforced at startup. In dev the app generates an ephemeral random key and logs a warning (tokens invalidate on every restart).
- Public `/api/auth/register` always creates an **employee** account. Admin accounts are created via `backend/scripts/create_admin.py` (or by an existing admin through `POST /api/admin/employees`).
- Admin login is two-factor: password + a 6-digit OTP printed to the backend terminal. OTPs are generated with `secrets.randbelow`, bound to a specific session, and consumed atomically on verification — concurrent admin logins don't collide.
- Login and OTP endpoints enforce a sliding-window rate limit of 10 requests / 60 s / IP (in-process; swap for Redis-backed slowapi before horizontal scaling).
- File uploads are validated for extension (`.pdf`, `.docx`, `.txt`), MIME type, and size (`MAX_UPLOAD_SIZE_MB`).
- The frontend runs inside a top-level React error boundary and shows a session-expiry banner in the last 5 minutes of the JWT lifetime so users can re-authenticate before the next request 401s.
- `backend/.env` and `.env.local` are git-ignored; never commit secrets.

---

## License

Academic graduation project. No license has been granted for redistribution. Contact the authors before reuse.
