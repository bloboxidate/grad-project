# PoliSync — Architecture

> **Single source of truth.** Update this file whenever you change the architecture, add a route, add a model, or change how a piece of the system talks to another. There are intentionally no other architecture docs in the repo.

---

## 1. What it is

A full-stack **Governance, Risk, and Compliance** web app:

- Admins upload and manage policy documents.
- An LLM-backed **Policy Gap Analyzer** audits a document against compliance frameworks (PCI DSS, ISO 27001, NIST CSF, SOC 2, COBIT 2019).
- An **Egyptian Legal Analyzer** runs the same audit pipeline against a fixed set of six Egyptian legal/regulatory texts (Data Protection Law 151/2020, CBE Banking Law 194/2020, CBE Cybersecurity Framework, FRA Cybersecurity Regs, NTRA Standards, EG-CERT Guidelines).
- A **policy chatbot** answers questions about uploaded policies using RAG over the indexed corpus.
- **Quizzes** are generated from policies or cybersecurity-awareness prompts, normalized for storage, repaired when the model emits invalid JSON, and tracked on a leaderboard.
- **PDF audit reports** are produced via a hybrid template + LLM pass with a PoliSync-branded cover page, donut chart, and running footer.

Two roles: `admin` and `employee`, with separate dashboards.

---

## 2. Stack

| Layer | Tech |
|---|---|
| Frontend | React 18, TypeScript, Vite 5, React Router 6, Tailwind CSS 3, Recharts |
| Backend | Python 3.11+ (3.12 tested), FastAPI, SQLAlchemy 2, Pydantic 2, Uvicorn |
| Database | SQLite (default `backend/db.sqlite3`), overridable via `DATABASE_URL` |
| Migrations | Alembic (SQLite batch mode for ALTER support) |
| Auth | JWT (python-jose, HS256), PBKDF2-SHA256 (passlib), per-session 6-digit OTP for admins, IP-keyed rate limiting on login/OTP |
| AI / LLM | **LM Studio** (native `/api/v1/chat` locally; OpenAI-compatible `/v1/chat/completions` when `model_choice` is GRC) for chat, gap analysis, Egyptian-legal analysis, quiz generation, audit-report enhancement, and embeddings. Optional remote OpenAI-compatible "GRC" model for analyzers and chat. |
| PDF | ReportLab (audit reports) |
| File parsing | `pypdf`, `python-docx` |
| Tests | pytest + pytest-asyncio (backend) |
| Run locally | `npm run dev` (Vite :3000, proxies `/api`) + `uvicorn main:app --reload` from `backend/` (:8000) |

---

## 3. Repository layout (source only)

**Intentionally tracked / meaningful paths.** Excluded from this mental map: `node_modules/`, `backend/.pytest_cache/`, `dist/` (build output), local `.env` secrets.

```
web_app/
├── ARCHITECTURE.md              This document
├── README.md                    Install + run
├── .gitignore
├── .env.example                 Frontend / root env hints
├── index.html                   Vite HTML shell
├── package.json, package-lock.json
├── vite.config.ts               Dev server + `/api` proxy to :8000
├── tailwind.config.js
├── postcss.config.js
├── tsconfig.json, tsconfig.*.json
├── public/
│   └── polisync-logo.svg        Favicon / static asset
├── fixtures/policies/           e.g. pci-dss-test.txt, Test_Policy_PCI_ISO27001.txt
├── src/
│   ├── main.tsx                 Theme init, ErrorBoundary, React root
│   ├── App.tsx                  Route table
│   ├── api.ts                   JWT-aware fetch helpers
│   ├── gapAnalysis.ts            Shared gap types + API payload normalization (PolicyGap + Egyptian)
│   ├── index.css                Tailwind entry
│   ├── vite-env.d.ts
│   ├── theme.ts                 Light/dark/system tokens
│   ├── useThemePreference.ts    Persisted theme preference
│   ├── assets/polisync-logo.svg In-app logo
│   ├── components/
│   │   ├── Layout.tsx           Shell + SessionExpiryBanner + Outlet
│   │   ├── Sidebar.tsx          Role-based navigation
│   │   ├── Header.tsx           Logout, theme
│   │   ├── ThemeSwitcher.tsx
│   │   ├── SessionExpiryBanner.tsx
│   │   ├── ErrorBoundary.tsx
│   │   ├── ProtectedRoute.tsx
│   │   ├── ChatBot.tsx          Chat UI + RAG citations + ModelSelector
│   │   ├── ModelSelector.tsx    Local vs GRC
│   │   ├── Card.tsx, Table.tsx
│   └── pages/
│       ├── Login.tsx
│       ├── NotFound.tsx
│       ├── AdminDashboard.tsx
│       ├── AdminEmployees.tsx
│       ├── PolicyGapAnalyzer.tsx
│       ├── EgyptianLegalAnalyzer.tsx
│       ├── AdminChatbot.tsx
│       ├── Gamification.tsx     Admin quiz generation + normalize DB + leaderboard
│       ├── Reports.tsx
│       ├── EmployeeDashboard.tsx
│       ├── PolicyDocuments.tsx
│       ├── PolicyChatbot.tsx
│       └── EmployeeGamification.tsx
└── backend/
    ├── main.py                  FastAPI app: chat, analyzers, reports, policy-documents, quiz, admin, RAG hooks
    ├── config.py                Environment + AI/RAG toggles
    ├── db.py                    Engine, SessionLocal, init_db(), SQLite ALTER patches
    ├── models.py                SQLAlchemy ORM
    ├── schemas.py               Pydantic DTOs
    ├── security.py              Hashing, JWT, production secret guard
    ├── docs_auth.py             /docs middleware + OTP wall
    ├── routers_auth.py          /api/auth/*
    ├── routers_policies.py      /api/policies/*
    ├── routers_gamification.py  Legacy /api/gamification/* (no current UI consumer)
    ├── file_validation.py       Upload size + extension + MIME rules
    ├── reindex_lock.py          SQLite row lock for RAG reindex
    ├── policy_gap.py            Document extract, gap prompts, gap JSON parsing + repair, small/large model paths
    ├── prompt_blocks.py         Shared analyzer prompt fragments
    ├── egyptian_legal.py        Fixed Egyptian catalog + prompts + response_prefix
    ├── policy_chat_rag.py       Chunk, embed, retrieve, index outcomes
    ├── lm_studio_embeddings.py  LM Studio /v1/embeddings client
    ├── audit_report.py          Compliance report + optional LLM polish
    ├── scripts/create_admin.py  CLI to seed an admin user
    ├── alembic.ini
    ├── requirements.txt
    ├── .env.example
    ├── migrations/
    │   ├── README.md
    │   ├── env.py
    │   ├── script.py.mako
    │   └── versions/0001_baseline.py
    └── tests/
        ├── conftest.py
        ├── test_audit_report.py
        ├── test_policy_gap_parse.py   parse_gaps_from_response / wrappers / hoisting
        ├── test_json_repair.py        _repair_unclosed_string_arrays, _balance_brackets
        └── test_quiz_repair_malformed.py
```

---

## 4. Backend

### 4.1 App startup (`main.py`)

- **CORS:** `CORS_ALLOWED_ORIGINS` (defaults include localhost:3000).
- **Startup:** `init_db()` + legacy SQLite column patches.
- **Routers:** `routers_auth`, `routers_policies`, `routers_gamification`.
- **Middleware:** `DocsAuthMiddleware` on `/docs`.
- **Security:** `security.py` enforces strong `JWT_SECRET_KEY` when `APP_ENV=production`.

### 4.2 Configuration (`config.py`, `security.py`)

See `.env.example` for the full list. Notable:

- `LM_STUDIO_BASE_URL`, `LM_STUDIO_MODEL`, `LM_STUDIO_GAP_VALIDATION_MODEL`, `LM_STUDIO_EMBEDDING_MODEL`
- `POLICY_GAP_MAX_DOC_CHARS`, `POLICY_GAP_DUAL_VALIDATION_ENABLED`, `POLICY_CHAT_RAG_*`, `GRC_MODEL_*`
- `MAX_UPLOAD_SIZE_MB`, `DATABASE_URL`, `POLICY_STORAGE_ROOT`

### 4.3 Database (`db.py`, `models.py`, `migrations/`)

- **Alembic** baseline: `migrations/versions/0001_baseline.py`
- **`init_db()`** remains for older DB files (adds columns idempotently).

**ORM models (summary):**

| Model | Role |
|---|---|
| User | auth, role, relations |
| Policy | uploaded policy file metadata + RAG status fields |
| PolicyRagChunk | embeddings + chunk text |
| PolicyAcknowledgement | user acknowledged policy |
| AnalyzedPolicyDocument | gap/Egyptian runs: `kind` ∈ `frameworks` \| `egyptian_legal`, `gaps_json`, `content_text` |
| AppLock | RAG reindex coordination |
| Game, GameCompletion | legacy gamification |
| GeneratedQuiz | `quiz_content` JSON string |
| QuizProgress, QuizAttempt | per-user quiz state + scores |

Datetime defaults use `models._utcnow()` (naive UTC from tz-aware now).

### 4.4 Auth (`routers_auth.py`, `security.py`)

- Per-session admin OTP store (`_admin_pending_sessions`), `/api/auth/login-json`, `/api/auth/verify-admin-otp`
- IP-keyed rate limits on login + OTP
- Endpoints: `register`, `login`, `login-json`, `verify-admin-otp`, `me`

### 4.5 File validation (`file_validation.py`)

Used by all upload paths: PDF/DOCX/TXT extensions, MIME allowlist, `MAX_UPLOAD_SIZE_MB` → HTTP 413.

### 4.6 Policies (`routers_policies.py`)

Upload, list, detail, replace file, download, acknowledge; optional background RAG index when enabled.

### 4.7 Chat (`main.py`)

- `POST /api/chat` — JSON body; optional RAG context; `model_choice` local\|grc; `local_model` primary\|validation\|slug
- `POST /api/chat-with-file` — multipart + same AI options

### 4.8 Policy Gap Analyzer (`policy_gap.py` + `main.py`)

1. `extract_text_from_content` / `_normalize_extracted_text` / truncate with `[Document truncated for length.]`
2. `build_gap_prompt_system_and_input` — **small model:** `SYSTEM_PROMPT_GAP_SMALL` + `_build_gap_user_prompt_small` (training-schema JSON); **large model:** `_build_gap_system_prompt_large` + `_build_gap_user_prompt_large`. Large-model **`response_prefix` is always `""`** returned to callers (meta still builds a prefix string internally for historical parity; primary gap flow does not prepend partial JSON).
3. `parse_gaps_from_response` (large path) or `parse_gaps_from_training_schema` (small path) + `enforce_expected_requirements`, optional dual validation.
4. Persists `AnalyzedPolicyDocument` with `kind="frameworks"`.

**`parse_gaps_from_response` resilience (high level):**

- Strips fences; **`_repair_unclosed_string_arrays`** for malformed `missingControls` / `recommendations` arrays
- Step 0: loose parse for top-level **`requirements`** or **`gaps`** arrays
- Normalizes text: unwrap LM `content`/`output`, slice arrays, merge split arrays, optional `response_prefix` prepend for Egyptian-style partial completion
- Steps 1–7: direct JSON array + truncated recovery; array-style repair; object with `gaps`/`requirements`; concatenated objects; wrap single object; greedy array substring; `_extract_json_objects`
- **`_gaps_from_list`** calls **`_hoist_nested_gaps_from_missing_controls`** (model sometimes nests a full next row inside `missingControls`)
- **`_try_parse_json_array_with_recovery`** / **`_try_parse_json_object_loose`**: final **`_balance_brackets`** attempt before giving up

**Large-model prompt:** opening Format line shows non-empty `missingControls` placeholder; OUTPUT FORMAT includes explicit **RIGHT (Compliant / Partial / Gap)** one-line examples with closed `missingControls` arrays.

**RAG:** After successful `POST /api/policy-gap-analysis`, background **`_auto_index_document_for_rag`** may index extracted text (not on reanalyze).

**Routes:** `POST /api/policy-gap-analysis`, `POST /api/policy-gap-analysis/reanalyze`, `GET .../documents`, `DELETE .../documents/{id}`

### 4.9 Egyptian Legal Analyzer (`egyptian_legal.py` + `main.py`)

- Fixed six-source catalog; seven keys per row (no `evidence`); shared **`prompt_blocks`**
- **`response_prefix`:** partial first JSON object ending at `"status": "` — user message asks the model to complete the line; **`parse_gaps_from_response`** receives this non-empty prefix
- **Deduping:** `_find_egyptian_legal_for_same_document` matches exact `(file_name, document_name)` then falls back to **basename + case-insensitive `file_name`** so upload vs from-existing does not duplicate rows; list endpoints **`_dedupe_analyzed_docs_by_basename`** (newest first) hide legacy duplicates in API responses
- **RAG:** same auto-index hook after upload / from-existing (not reanalyze)

**Routes:** frameworks, documents, source-documents, POST upload, POST from-existing, POST reanalyze, DELETE document

### 4.10 Policy Chatbot RAG (`policy_chat_rag.py`, `lm_studio_embeddings.py`)

Indexing and retrieval as before; chunk labels include policy title/description for traceability. Gap/Egyptian scoring does not use RAG; chatbot does.

### 4.11 Audit report (`audit_report.py`, PDF in `main.py`)

Template + optional LLM enhancement; compliance JSON filtered to `kind="frameworks"`. PDF branding with donut + footer.

**Routes:** `GET /api/reports/compliance`, `GET /api/reports/audit-pdf`

### 4.12 Policy documents (cross-analyzer) (`main.py`)

- `GET /api/policy-documents` — public metadata list
- `GET /api/policy-documents/{id}/text` — extracted text for viewers
- `GET /api/policy-documents/{id}/download` — download helper
- Deletes remain on the analyzer-specific DELETE routes

### 4.13 Quizzes (`main.py`)

**Generation:** `POST /api/quiz/generate` — LM Studio builds JSON `{"questions":[{question, options, correct_index}, ...]}`.

**Normalization (`_normalize_quiz_content`):**

- Unwrap LM Studio wrapper `output[].content`
- Unwrap **double-encoded JSON** (JSON string whose value is the quiz object)
- Strip markdown fences; run **`_extract_quiz_json`** which:
  - Applies **`_repair_missing_options_array_close_before_correct_index`** — fixes missing `]` before `,"correct_index": N` (common model mistake)
  - Parses with **`json.JSONDecoder().raw_decode`** from first `{` (string-safe vs naive brace counting)
  - Accepts `choices` / `correctIndex` / `Questions`; clamps `correct_index` vs option count; caps at 10 questions and pads options to 4 for storage

**List:** `GET /api/quiz/generated` — list all stored generated quizzes (metadata for admin UI).

**Read path:** `GET /api/quiz/generated/{id}` runs normalization; if extracted quiz JSON validates and differs from stored bytes, **persists** the fixed `quiz_content` (lazy repair).

**Maintenance:** `POST /api/admin/quiz/normalize-database` — batch re-normalize all `GeneratedQuiz` rows.

**Play / progress:** `GET/PUT/DELETE .../progress`, `POST .../complete`, `GET /api/quiz/leaderboard`, `DELETE` generated quiz.

### 4.14 Other `main.py` endpoints

| Method | Path |
|---|---|
| GET | `/api/admin/dashboard-stats` |
| GET/POST/PATCH/DELETE | `/api/admin/employees`, `/api/admin/employees/{id}/password` |
| POST | `/api/admin/reindex-policy-chat-rag` |
| GET | `/api/health`, `/api/models-status`, `/api/test-lm-studio` |

### 4.15 Legacy gamification API (`routers_gamification.py`)

`/api/gamification/*` games + completions — no active UI.

### 4.16 Docs auth (`docs_auth.py`)

`/docs-login`, `/docs-auth`, middleware gate.

### 4.17 Shared prompts (`prompt_blocks.py`)

`compliant_checklist_block`, `planned_future_rule_block`, `severity_guidance_block`, `recommendations_guidance_block`, `truncation_guidance_block` — **no** `evidence_rule_block`; gap JSON has no `evidence` key.

---

## 5. Frontend

### 5.1 Build

- `vite.config.ts` — dev :3000, proxy `/api` → backend
- `tailwind.config.js` + `postcss.config.js`
- Production: `npm run build` → `dist/`

### 5.2 Routing (`App.tsx`)

- `/login`
- `/admin/*` — Dashboard, Employees, Policy Gap, Egyptian Legal, Chatbot, Gamification, Reports
- `/employee/*` — Dashboard, Policy Documents, Chatbot, Gamification (quizzes)
- `main.tsx` wraps `<App/>` in `<ErrorBoundary/>`

### 5.3 API (`api.ts`)

Bearer token, 401/403 → clear + redirect `/login`.

### 5.4 Layout & chrome

`Layout`, `Sidebar`, `Header`, `ThemeSwitcher`, `SessionExpiryBanner`, `ProtectedRoute`.

### 5.5 Pages (behavioral notes)

- **PolicyGapAnalyzer** — frameworks multi-select, upload/reanalyze, Local/GRC + dual validation + local model picker; gap table (no Evidence column). Uses `gapAnalysis.ts` to coerce API gaps into `GapItem[]`.
- **EgyptianLegalAnalyzer** — fixed frameworks; from-existing picker; merge/replace analyzed rows; same table shape. Shares `gapAnalysis.ts` for row normalization and charts.
- **Gamification (admin)** — generate quiz, list/delete, view raw, **Normalize quiz database** button calling `/api/admin/quiz/normalize-database`; `parseQuizContentForView` uses same **`repairMissingOptionsArrayClose`** as employee flow when previewing.
- **EmployeeGamification** — **`repairMissingOptionsArrayClose`**, double-JSON unwrap, `output` wrapper handling, `choices`/`correctIndex`/`Questions`, option-list clamp when `correct_index` references >4 options; interactive MCQ or fallback raw panel.
- **ChatBot** — shared on AdminChatbot + PolicyChatbot (`storageKey` differs).

### 5.6 Branding

`src/assets/polisync-logo.svg`, `public/polisync-logo.svg`.

---

## 6. Data flow (condensed)

1. **Auth** → JWT (+ admin OTP) → `Authorization` header on all API calls.
2. **Policy upload** → validated file → disk + DB → optional RAG background job.
3. **Chat** → embed query → score chunks → LM Studio → citations to UI.
4. **Gap / Egyptian** → extract text → prompts (`prompt_blocks` + analyzer-specific format) → LM Studio → **`parse_gaps_from_response`** (+ repairs) → `AnalyzedPolicyDocument` → UI tables; optional RAG index job on new Egyptian/gap upload paths.
5. **Quiz** → LM output → **`_normalize_quiz_content`** / **`_extract_quiz_json`** (incl. bracket repair) → `GeneratedQuiz`; employee fetch may lazy-fix DB row; UI parser mirrors repairs.
6. **Audit PDF** → compliance data + optional AI → ReportLab PDF.

---

## 7. Local development, testing, deployment

### 7.1 Run

See `README.md`.

### 7.2 Migrations

```bash
cd backend
alembic upgrade head
alembic stamp head    # if DB already created by init_db
```

### 7.3 Tests (`backend/tests/`)

```bash
cd backend
pytest
```

| File | Focus |
|---|---|
| `test_audit_report.py` | Status normalization, gap coercion, grouping, template/AI report builder |
| `test_policy_gap_parse.py` | `requirements`/`gaps` wrappers, hoisting nested rows from `missingControls` |
| `test_json_repair.py` | Quiz-style JSON repair helpers used by gap parser |
| `test_quiz_repair_malformed.py` | Missing `]` before `correct_index` in quiz `options` |

`conftest.py` adds `backend/` to `sys.path`.

---

## 8. When to update this file

Update `ARCHITECTURE.md` in the **same change** whenever you:

- Add/remove/rename routes, models, migrations, or env vars
- Change RAG, prompts, parser repairs, or model routing
- Add/remove frontend pages or shared components
- Change auth, rate limits, upload rules, or quiz schema handling
- Add dependencies or change how the app is built/deployed

If this file disagrees with the code, treat the code as truth and **fix the doc** (or fix the code deliberately, then the doc).
