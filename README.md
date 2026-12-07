# MemoryMesh — Conflict-Aware Long-Term AI Memory

> *Remember intelligently. Resolve contradictions. Understand context.*

MemoryMesh is a full-stack, conflict-aware AI memory platform that extracts structured facts from natural conversations using the **Google Gemini API**, orchestrates memory decisions via a **7-node LangGraph workflow**, performs hybrid **FAISS + MongoDB** semantic & metadata retrieval, resolves temporal and semantic contradictions safely without silently overwriting truth, and visualizes memory evolution through an interactive **React Flow Knowledge Graph**, **Memory Timeline**, and **Recharts Analytics**.

---

## Key Features

- **Structured Fact Extraction (`Gemini API`)**: Converts natural-language messages into validated Pydantic facts (`entity`, `attribute`, `value`, `relationship`, `context`, explicit `valid_from`/`valid_to`, and `explicit` vs. `inferred` distinction) without inventing missing dates.
- **Conflict-Aware Decision Engine**: Evaluates incoming facts against active and disputed memories using deterministic rules plus Gemini disambiguation for ambiguous cases:
  - `ADD` — Store a new independent memory
  - `UPDATE` — Supersede a prior memory with full bi-temporal lineage (`supersedes` / `superseded_by`)
  - `COEXIST` — Retain multiple compatible or multi-valued facts concurrently
  - `REJECT` — Block low-confidence inferred claims contradicting explicit active memories
  - `NEEDS_CONFIRMATION` — Flag contradictions for human review before mutating active truth
- **Hybrid Semantic & Temporal Retrieval**: Combines MongoDB metadata queries with `SentenceTransformers` (`all-MiniLM-L6-v2`) + `FAISS` cosine similarity and present/past-tense query weighting.
- **7-Node LangGraph Chat Pipeline (`POST /api/chat`)**: Extracts facts, retrieves context, detects contradictions, routes immediate updates vs. confirmation requests, and generates grounded answers citing exact memory IDs (with automatic deterministic fallback if Gemini is unavailable).
- **Interactive Full-Stack UI**:
  - **Landing & Dashboard** (`LandingPage`, `DashboardPage`): Live MongoDB & Gemini health indicators, memory stats, and recent events
  - **Memory Chat** (`ChatPage`): Context-aware conversation with inline conflict resolution and LangGraph workflow trace
  - **Memory Explorer** (`ExplorerPage`): Search and filter active, historical, disputed, and inferred memories
  - **Memory Timeline** (`TimelinePage`): Chronological audit trail of creations, supersessions, and resolutions
  - **Knowledge Graph** (`KnowledgeGraphPage`): Interactive React Flow entity–fact–relationship graph
  - **Analytics & Demo Workspace** (`AnalyticsPage`, `DemoWorkspacePage`): Recharts visualizations and one-click reproducible conflict demo (`workspace_id=demo`)

---

## Architecture

### Tech Stack
- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, React Flow (`@xyflow/react`), Recharts, Lucide Icons
- **Backend (`backend/`)**: Python FastAPI, Pydantic v2, Motor (async MongoDB), LangGraph, Google GenAI SDK (`google-genai`), SentenceTransformers + FAISS
- **Database**: MongoDB / MongoDB Atlas (`memories`, `conflicts`, `timeline_events`, `chat_messages`)

### LangGraph 7-Node Pipeline (`POST /api/chat`)

```text
Input
  → extract_facts
  → retrieve_memories (MongoDB metadata + FAISS semantic similarity)
  → detect_conflicts
  → classify_decision (ADD | UPDATE | COEXIST | REJECT | NEEDS_CONFIRMATION)
  ├── update_memory (safe persistence + bi-temporal lineage)
  └── request_confirmation (pending conflict saved; active truth preserved)
  → generate_response (grounded answer citing memory IDs)
```

### Project Structure

```text
memorymesh/
├── .env.example                 # Environment variable template
├── .gitignore
├── README.md
├── backend/
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py              # FastAPI entrypoint & CORS setup
│   │   ├── core/config.py       # Pydantic settings & env resolution
│   │   ├── db/mongodb.py        # Async Motor client & index setup
│   │   ├── models/memory.py     # Fact, memory, conflict & chat schemas
│   │   ├── api/                 # Health, memories, chat & analytics routes
│   │   ├── services/            # Gemini, extraction, conflict, retrieval, graph, analytics, demo
│   │   └── workflows/           # 7-node LangGraph orchestration
│   └── tests/
│       ├── conftest.py
│       └── test_memorymesh.py
└── frontend/
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx
        ├── components/          # Layout, navigation & shared state views
        ├── hooks/               # Workspace state hook
        ├── pages/               # Dashboard, Chat, Explorer, Timeline, Graph, Analytics, Demo
        ├── services/api.ts      # Typed FastAPI client
        └── types/memory.ts
```

---

## Environment Configuration

1. Copy `.env.example` into `backend/.env` (or `.env` at the project root) and fill in your credentials (**never commit `.env` files**):
   ```bash
   cp .env.example backend/.env
   ```
2. Configure backend variables in `backend/.env`:
   - `MONGODB_URI`: Local `mongodb://localhost:27017` or MongoDB Atlas SRV string
   - `MONGODB_DB_NAME`: `memorymesh`
   - `GEMINI_API_KEY`: Your Google Gemini API key
   - `GEMINI_MODEL`: `gemini-2.5-flash`
   - `CORS_ORIGINS`: `http://localhost:5173,http://127.0.0.1:5173`
3. Configure frontend variables in `frontend/.env`:
   ```env
   VITE_API_BASE_URL=http://localhost:8000
   ```

---

## Installation & Running Locally

### 1. Backend (FastAPI)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Verify backend health and interactive API docs:
- Health check: `http://localhost:8000/health`
- Swagger UI: `http://localhost:8000/docs`

### 2. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev -- --host 0.0.0.0
```

Open `http://localhost:5173` in your browser.

---

## Key API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Service, MongoDB, Gemini verification, and embedding backend status |
| `GET` | `/api/dashboard/stats` | Live dashboard metrics and recent events |
| `GET` | `/api/analytics` | Time-series activity, source distribution, and decision counts |
| `GET` | `/api/memories` | Search and filter memories (`status`, `search`, `statement_type`) |
| `GET` | `/api/memories/{memory_id}` | Fetch single memory record |
| `GET` | `/api/memories/history/{memory_id}` | Full temporal lineage (`supersedes` / `superseded_by`) & events |
| `GET` | `/api/memories/timeline` | Chronological memory lifecycle events |
| `GET` | `/api/memories/graph` | React Flow nodes & edges for Knowledge Graph |
| `GET` | `/api/memories/conflicts` | List pending and resolved conflict records |
| `POST` | `/api/memories/extract` | Gemini structured fact extraction |
| `POST` | `/api/memories/process` | Extract + run conflict detection & temporal reasoning |
| `POST` | `/api/memories/resolve` | Approve update, allow coexistence, or reject pending conflict |
| `POST` | `/api/chat` | Execute 7-node LangGraph workflow & context-aware chat |
| `GET` | `/api/chat/history` | Retrieve workspace chat history |
| `POST` | `/api/demo/load` | Load reproducible Demonstration Mode scenario (`workspace_id=demo`) |
| `DELETE` | `/api/demo/reset` | Reset isolated Demo Workspace |

---

## Testing

Run backend automated tests (against local MongoDB on port `27017` using isolated `memorymesh_test` DB):

```bash
cd backend
TEST_MONGODB_URI=mongodb://localhost:27017 .venv/bin/pytest -v
```

Run frontend linting, TypeScript checks, and production build:

```bash
cd frontend
npm run lint
npx tsc -b --noEmit
npm run build
```

---

## Deployment

1. **Database**: Provision a **MongoDB Atlas** cluster, create a database user, allow network access, and set `MONGODB_URI`.
2. **Backend (Render / Railway / Cloud Run)**:
   - Build command: `pip install -r backend/requirements.txt`
   - Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Environment variables: `MONGODB_URI`, `MONGODB_DB_NAME`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `CORS_ORIGINS=https://your-frontend-domain.com`
3. **Frontend (Vercel / Netlify / Cloudflare Pages)**:
   - Root directory: `frontend`
   - Build command: `npm run build`
   - Output directory: `dist`
   - Environment variable: `VITE_API_BASE_URL=https://your-backend-domain.com`
