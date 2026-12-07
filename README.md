# MemoryMesh — Conflict-Aware Long-Term AI Memory

![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Workflow-1C3C3C)
![MongoDB](https://img.shields.io/badge/MongoDB-Motor%20Async-47A248?logo=mongodb&logoColor=white)
![Gemini](https://img.shields.io/badge/Google%20Gemini-2.5%20Flash-4285F4?logo=google&logoColor=white)

> *Remember intelligently. Resolve contradictions. Understand context.*

**MemoryMesh** is a full-stack, conflict-aware long-term AI memory platform built with **FastAPI**, **LangGraph**, **Google Gemini**, **FAISS + SentenceTransformers**, **MongoDB**, and **React + TypeScript**. Instead of blindly appending or overwriting facts, MemoryMesh detects temporal and semantic contradictions, tracks bi-temporal lineage, requests human confirmation on ambiguous conflicts, and visualizes memory evolution through an interactive knowledge graph, timeline, and analytics dashboard.

---

## Problem Statement

Conventional AI chat assistants and vector-RAG memory pipelines suffer from four core failure modes:
1. **Silent Overwrites & Stale Truths**: Storing `"I joined Microsoft after leaving Google"` alongside `"I work at Google"` creates contradictory embeddings where outdated facts pollute present-tense answers.
2. **Loss of Temporal Lineage**: Overwriting old records destroys historical context needed for past-tense queries (*"Where did I work previously?"*).
3. **False Conflict Merging**: Coexisting facts across distinct contexts (e.g., living in Ranchi while working in Delhi, or liking both Python and Java) get mistakenly collapsed.
4. **Unverified Inferences**: Low-confidence assumptions can override explicitly stated facts unless provenance and certainty are tracked separately.

MemoryMesh solves these problems by pairing **Gemini structured extraction** with a **deterministic conflict-resolution engine** and **bi-temporal MongoDB storage**.

---

## Key Features

- **Structured Fact Extraction (`Gemini API`)**: Extracts atomic facts (`entity`, `entity_type`, `attribute`, `value`, `target_type`, `relationship`, `context`, explicit `valid_from`/`valid_to`, `statement_type`, `transition_cue`, `replaces_value`, and `is_negation`) validated via Pydantic v2 without inventing missing dates.
- **5-Way Conflict Resolution Engine**:
  - `ADD` — Store a new independent memory
  - `UPDATE` — Supersede a prior memory while preserving historical lineage (`supersedes` / `superseded_by`)
  - `COEXIST` — Retain compatible multi-valued or multi-context facts side by side
  - `REJECT` — Block low-confidence inferred claims contradicting explicit active memories
  - `NEEDS_CONFIRMATION` — Mark disputed records and queue pending conflicts for human review
- **Hybrid Semantic & Temporal Retrieval**: Combines MongoDB metadata matching with `SentenceTransformers` (`all-MiniLM-L6-v2`) + `FAISS` vector similarity (with hashed n-gram fallback if local model loading fails) and present/past-tense query ranking.
- **7-Node LangGraph Chat Pipeline (`POST /api/chat`)**: Orchestrates extraction, retrieval, conflict detection, decision classification, safe persistence or confirmation queuing, and grounded response generation citing exact memory IDs (with automatic deterministic fallback if Gemini is unavailable).
- **Interactive Full-Stack Web App**:
  - **Landing & Dashboard** (`LandingPage`, `DashboardPage`): Live MongoDB & Gemini health status (`Connected`, `Key Missing`, `Connection Error`), memory counts, and recent lifecycle events
  - **Memory Chat** (`ChatPage`): Grounded Q&A, inline conflict resolution buttons, and step-by-step LangGraph execution trace
  - **Memory Explorer** (`ExplorerPage`): Search and filter active, historical, disputed, and inferred records
  - **Memory Timeline** (`TimelinePage`): Chronological audit log of creations, supersessions, and user confirmations
  - **Knowledge Graph** (`KnowledgeGraphPage`): Interactive `@xyflow/react` graph of entities, facts, and `replaced_by` edges
  - **Analytics & Demo Mode** (`AnalyticsPage`, `DemoWorkspacePage`): Recharts dashboards and one-click reproducible conflict demo (`workspace_id=demo`)

---

## Architecture

```mermaid
flowchart TD
    UI["React 18 + Vite Frontend (Tailwind, React Flow, Recharts)"] -->|REST JSON| API["FastAPI Backend + CORS"]
    API --> Health["/health (MongoDB Ping + Gemini Verification)"]
    API --> MemAPI["/api/memories/* (Extract, Process, Resolve, Graph, Timeline)"]
    API --> ChatAPI["/api/chat (LangGraph Orchestrator)"]

    subgraph LG["7-Node LangGraph Workflow"]
        N1["1. extract_facts (Gemini JSON)"] --> N2["2. retrieve_memories (MongoDB + FAISS)"]
        N2 --> N3["3. detect_conflicts"]
        N3 --> N4["4. classify_decision"]
        N4 -->|Immediate| N5["5. update_memory"]
        N4 -->|Ambiguous / Negation| N6["6. request_confirmation"]
        N5 --> N7["7. generate_response (Gemini or Deterministic Fallback)"]
        N6 --> N7
    end

    ChatAPI --> LG
    MemAPI --> Services["Extraction / Conflict / Retrieval / Graph / Analytics Services"]
    Services --> Gemini["Google Gemini API (google-genai)"]
    Services --> FAISS["FAISS + SentenceTransformers"]
    Services --> Mongo[("MongoDB: memories, conflicts, timeline_events, chat_messages")]
```

---

## Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, `@xyflow/react`, Recharts, React Router, Lucide Icons |
| **Backend** | Python 3.13, FastAPI, Uvicorn, Pydantic v2, `pydantic-settings`, Motor (async MongoDB) |
| **AI & Orchestration** | LangGraph, LangChain Core, Google GenAI SDK (`google-genai`), SentenceTransformers, `faiss-cpu` |
| **Database** | MongoDB / MongoDB Atlas (`memories`, `conflicts`, `timeline_events`, `chat_messages`) |
| **Testing & Tooling** | `pytest`, `pytest-asyncio`, `httpx`, ESLint, TypeScript (`tsc`) |

---

## Project Structure

```text
memorymesh/
├── .env.example                 # Root environment template (placeholders only)
├── .gitignore                   # Excludes .env files, .venv, node_modules, dist, caches
├── README.md
├── backend/
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py              # FastAPI app, lifespan & CORS middleware
│   │   ├── core/config.py       # Settings loader (.env / backend/.env) & key validation
│   │   ├── db/mongodb.py        # Async Motor client, health check & index creation
│   │   ├── models/memory.py     # Pydantic schemas for facts, memories, conflicts & chat
│   │   ├── api/                 # routes_health, routes_memories, routes_chat, routes_analytics
│   │   ├── services/            # gemini_client, extraction, conflict, retrieval, embedding, graph, analytics, demo
│   │   └── workflows/           # memory_workflow.py (7-node LangGraph StateGraph)
│   └── tests/
│       ├── conftest.py
│       └── test_memorymesh.py
└── frontend/
    ├── package.json
    ├── vite.config.ts
    ├── tailwind.config.js
    └── src/
        ├── App.tsx
        ├── main.tsx
        ├── components/          # Layout (live health sidebar), ConflictResolutionPanel, MemoryDetailDrawer, badges
        ├── hooks/useWorkspace.tsx
        ├── pages/               # Landing, Dashboard, Chat, Explorer, Timeline, KnowledgeGraph, Analytics, DemoWorkspace
        ├── services/api.ts      # Typed HTTP client using VITE_API_BASE_URL
        └── types/memory.ts
```

---

## Environment Variables

Copy `.env.example` into `backend/.env` (or `.env` at the root). Never commit real `.env` files or API keys.

| Variable | Location | Description | Default / Example |
|---|---|---|---|
| `APP_NAME` | Backend | Application display name | `MemoryMesh` |
| `APP_ENV` | Backend | Environment name | `development` |
| `LOG_LEVEL` | Backend | Logging level | `INFO` |
| `CORS_ORIGINS` | Backend | Comma-separated allowed origins | `http://localhost:5173,http://127.0.0.1:5173` |
| `MONGODB_URI` | Backend | Local MongoDB or MongoDB Atlas SRV URI | `mongodb://localhost:27017` |
| `MONGODB_DB_NAME` | Backend | MongoDB database name | `memorymesh` |
| `GEMINI_API_KEY` | Backend | Google Gemini API key (required for AI extraction/chat) | `your_gemini_api_key_here` |
| `GEMINI_MODEL` | Backend | Gemini model identifier | `gemini-2.5-flash` |
| `GEMINI_TIMEOUT_SECONDS` | Backend | Gemini API request timeout (seconds) | `30` |
| `EMBEDDING_MODEL` | Backend | SentenceTransformer embedding model | `all-MiniLM-L6-v2` |
| `FAISS_INDEX_DIR` | Backend | Directory for FAISS artifacts | `./data/faiss_index` |
| `VITE_API_BASE_URL` | `frontend/.env` | Backend API base URL used by Vite client | `http://localhost:8000` |

---

## Installation & Local Development

### Prerequisites
- Python `3.11+`
- Node.js `18+` & `npm`
- Running MongoDB instance (`mongodb://localhost:27017` or MongoDB Atlas URI)

### 1. Backend Setup (FastAPI)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example .env
# Edit backend/.env to set MONGODB_URI and GEMINI_API_KEY
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- Health endpoint: `http://localhost:8000/health`
- Swagger UI docs: `http://localhost:8000/docs`

### 2. Frontend Setup (React + Vite)

```bash
cd frontend
npm install
echo "VITE_API_BASE_URL=http://localhost:8000" > .env
npm run dev -- --host 0.0.0.0
```

- Frontend URL: `http://localhost:5173`

---

## API Documentation

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Returns MongoDB status, live Gemini verification (`connected` / `key_missing` / `connection_error`), and embedding backend |
| `GET` | `/api/dashboard/stats` | Workspace memory counts, conflict totals, and recent timeline events |
| `GET` | `/api/analytics` | Time-series activity, source distribution, status breakdown, and decision counts |
| `GET` | `/api/memories` | List/filter memories by `workspace_id`, `status`, `search`, `entity`, and `statement_type` |
| `GET` | `/api/memories/{memory_id}` | Fetch a single memory record |
| `GET` | `/api/memories/history/{memory_id}` | Retrieve full `supersedes` / `superseded_by` lineage and related events |
| `GET` | `/api/memories/timeline` | Chronological lifecycle event stream |
| `GET` | `/api/memories/graph` | React Flow nodes & edges for Knowledge Graph visualization |
| `GET` | `/api/memories/conflicts` | List conflict records filtered by `resolution_status` |
| `POST` | `/api/memories/extract` | Extract structured facts from text via Gemini (`save_to_db` optional) |
| `POST` | `/api/memories/process` | Run extraction (or direct fact) through conflict detection & temporal persistence |
| `POST` | `/api/memories/resolve` | Resolve a pending conflict (`approve_update`, `approve_coexist`, or `reject`) |
| `POST` | `/api/chat` | Run the 7-node LangGraph workflow and persist conversation history |
| `GET` | `/api/chat/history` | Retrieve workspace chat messages |
| `POST` | `/api/demo/load` | Populate reproducible Demo Workspace (`workspace_id=demo`) |
| `DELETE` | `/api/demo/reset` | Clear Demo Workspace data |

---

## Testing

### Backend Tests
Run the `pytest` suite against a local MongoDB instance (uses an isolated `memorymesh_test` database):

```bash
cd backend
TEST_MONGODB_URI=mongodb://localhost:27017 .venv/bin/pytest -v
```

### Frontend Checks

```bash
cd frontend
npm run lint
npx tsc -b --noEmit
npm run build
```

---

## Contributing

Contributions are welcome! To contribute:
1. Fork the repository and create a feature branch (`git checkout -b feat/your-feature`).
2. Keep secrets out of commits (never commit `.env`, `backend/.env`, or `frontend/.env`).
3. Run backend tests (`pytest`) and frontend checks (`npm run lint && npx tsc -b --noEmit`) before opening a Pull Request.
4. Open a Pull Request describing the motivation, changes, and verification steps.
