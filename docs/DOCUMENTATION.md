# RAG Eval Dashboard

A production-ready **RAG observability platform** that monitors, evaluates, and improves the performance of retrieval-augmented generation systems. Think Datadog/Grafana, but specifically for RAG pipelines.

---

## Table of Contents

1. [What This Is](#what-this-is)
2. [Architecture](#architecture)
3. [Data Flow](#data-flow)
4. [Quick Start](#quick-start)
5. [Project Structure](#project-structure)
6. [Backend Services](#backend-services)
7. [Frontend Pages](#frontend-pages)
8. [Database Schema](#database-schema)
9. [Evaluation Metrics](#evaluation-metrics)
10. [API Reference](#api-reference)
11. [Configuration](#configuration)
12. [Integration Options](#integration-options)
13. [Milvus Integration](#milvus-integration)
14. [The Sync Workflow](#the-sync-workflow)
15. [Deployment](#deployment)
16. [Troubleshooting](#troubleshooting)
17. [Cost Estimates](#cost-estimates)
18. [Roadmap](#roadmap)

---

## What This Is

### The problem

When you deploy a RAG (Retrieval-Augmented Generation) chatbot, you have no visibility into:
- Whether it's hallucinating answers
- Whether the retriever is finding the right documents
- Whether quality is degrading over time
- Which queries consistently fail

### The solution

This system:
- **Logs** every chat turn (query, retrieved docs, answer, metadata)
- **Evaluates** answer quality with automated metrics (faithfulness, relevance, correctness)
- **Visualizes** trends, failures, and model comparisons in a dashboard
- **Alerts** when metrics drop below thresholds
- **Compares** models and retrievers side-by-side

Works with **any** RAG stack — vector DBs (Milvus, Qdrant, Pinecone), graph DBs (Neo4j), BM25, hybrid retrieval, etc.

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────────────┐
│                      YOUR PRODUCTION RAG SYSTEM                         │
│                                                                          │
│  Users → Frontend → Backend → AI Service → Vector/Graph DB              │
│                          ↓                   (Milvus, Neo4j, etc.)      │
│                      Chat history                                       │
└────────────────────────────┬─────────────────────────────────────────────┘
                             │
                             │ (push via SDK or pull via sync)
                             ▼
┌──────────────────────────────────────────────────────────────────────────┐
│                       RAG EVAL DASHBOARD                                │
│                                                                          │
│  ┌─────────────┐   ┌─────────────────┐   ┌────────────┐                │
│  │  Frontend   │──►│ FastAPI Backend │──►│ PostgreSQL │                │
│  │  (React)    │   │   (Python)      │   │  + Redis   │                │
│  │   :5173     │   │     :8000       │   │   :5432    │                │
│  └─────────────┘   └─────────────────┘   └────────────┘                │
│                                                                          │
│  Backend services:                                                       │
│    - Logging       (POST /log → store interaction)                      │
│    - Evaluation    (compute metrics)                                    │
│    - Dashboard     (aggregation queries + Redis cache)                  │
│    - Alerting      (periodic threshold checks)                          │
│    - Milvus        (browse + sync external Milvus data)                 │
│    - Worker        (async queue for batch eval)                         │
└──────────────────────────────────────────────────────────────────────────┘
```

---

## Data Flow

### Ingestion paths (pick one)

**Path 1 — Push from your RAG app:**
```
Your chat app → HTTP POST /api/v1/log → Dashboard stores + evaluates
```

**Path 2 — SDK decorator:**
```python
@client.trace(model_name="qwen-2.5", retriever_name="milvus")
def my_rag(query): ...  # auto-logs every call
```

**Path 3 — Passive sync from Milvus (no code changes):**
```
Dashboard → pulls conversations_* collection from Milvus
         → re-retrieves docs per turn
         → logs + evaluates each turn
```

### What happens after ingestion

```
1. Interaction stored in Postgres rag_interactions
2. Evaluation engine computes 4 metrics:
   - Faithfulness (answer grounded in context?)
   - Answer Relevance (answer addresses query?)
   - Context Relevance (right docs retrieved?)
   - Answer Correctness (matches ground truth? optional)
3. Scores stored in evaluation_results
4. Alert rules checked — fire events if thresholds breached
5. Dashboard queries aggregate everything (cached in Redis)
```

---

## Quick Start

### Prerequisites

- **Docker Desktop** (for Postgres + Redis)
- **Python 3.11+**
- **Node.js 18+**

### 1. Clone & install

```powershell
cd d:\projects\RAG_eval
python -m venv env
.\env\Scripts\Activate.ps1
pip install -r requirements.txt
cd frontend
npm install
cd ..
```

### 2. Configure `.env`

Copy `.env.example` → `.env`, fill in:

```
RAGEVAL_DATABASE_URL=postgresql+asyncpg://rageval:rageval@localhost:5432/rageval
RAGEVAL_REDIS_URL=redis://localhost:6379/0

# For Milvus integration (optional)
RAGEVAL_MILVUS_HOST=10.0.3.55
RAGEVAL_MILVUS_PORT=19530
RAGEVAL_MILVUS_EMBEDDING_MODEL=text-embedding-3-large
RAGEVAL_MILVUS_EMBEDDING_DIM=2048
RAGEVAL_OPENAI_API_KEY=sk-...

# Optional auth for remote access
RAGEVAL_API_KEY=
```

Generate an API key:
```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

### 3. Start services

```powershell
# Terminal 1 — infrastructure
docker compose up -d postgres redis

# Terminal 2 — backend API
uvicorn backend.main:app --reload

# Terminal 3 — frontend
cd frontend
npm run dev
```

Or use the one-liner: `.\start.ps1`

### 4. Access

- **Dashboard:** http://localhost:5173
- **API docs:** http://localhost:8000/docs

### 5. Load data

**Option A — fake seed data:**
```powershell
python scripts/seed_data.py
```

**Option B — sync from Milvus:**
Explorer page → click **Sync** on a tenant

**Option C — push from your RAG:** see [Integration Options](#integration-options)

---

## Project Structure

```
RAG_eval/
├── backend/
│   ├── main.py                        # FastAPI entry point
│   ├── shared/
│   │   ├── config/settings.py         # Pydantic settings (env vars)
│   │   ├── db/database.py             # SQLAlchemy async engine
│   │   ├── schemas/
│   │   │   ├── models.py              # ORM models (tables)
│   │   │   └── api_schemas.py         # Pydantic request/response
│   │   └── utils/cache.py             # Redis cache helpers
│   ├── services/
│   │   ├── logging_service/           # POST /log
│   │   ├── evaluation_service/        # /evaluate + metrics engine
│   │   ├── dashboard_service/         # /metrics, /failures, /compare
│   │   ├── alerting_service/          # /alerts + periodic checker
│   │   └── milvus_service/            # /milvus/* (browse + sync)
│   └── workers/
│       └── evaluation_worker.py       # Redis-queue consumer
│
├── frontend/
│   ├── src/
│   │   ├── App.jsx                    # Router + sidebar
│   │   ├── pages/
│   │   │   ├── Overview.jsx
│   │   │   ├── Queries.jsx
│   │   │   ├── Failures.jsx
│   │   │   ├── Compare.jsx
│   │   │   ├── Alerts.jsx
│   │   │   └── Explorer.jsx           # Milvus browser + sync
│   │   ├── components/ScoreBadge.jsx
│   │   ├── hooks/useApi.js
│   │   ├── utils/api.js
│   │   └── styles/global.css
│   ├── package.json
│   ├── vite.config.js
│   └── Dockerfile
│
├── sdk/
│   └── client.py                      # Python SDK for RAG apps
│
├── scripts/
│   ├── seed_data.py                   # Generate fake test data
│   └── sync_from_milvus.py            # CLI sync tool
│
├── examples/
│   ├── integrate_rag.py               # 4 integration methods
│   ├── remote_rag.py                  # Remote deployment guide
│   └── tnt_milvus_rag.py              # Tenant-specific template
│
├── tests/                             # (scaffolded)
├── docker-compose.yml
├── Dockerfile.backend
├── requirements.txt
├── pyproject.toml
├── start.ps1                          # Windows one-liner launcher
├── .env.example
├── ARCHITECTURE.md
└── README.md
```

---

## Backend Services

### 1. Logging Service
**Route prefix:** `/api/v1/log`

Receives RAG interactions from any source.

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/log` | Store interaction + trigger eval |
| GET | `/log/interactions` | List interactions (filterable) |
| GET | `/log/interactions/{id}` | Get single interaction detail |
| GET | `/log/stats` | Total counts + models/retrievers |

### 2. Evaluation Service
**Route prefix:** `/api/v1/evaluate`

Runs metrics on logged data. Uses `sentence-transformers/all-MiniLM-L6-v2` locally (no external APIs needed).

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/evaluate` | Evaluate one interaction |
| POST | `/evaluate/batch` | Evaluate many (sync) |
| POST | `/evaluate/queue` | Queue async job (via Redis) |

### 3. Dashboard Service
**Route prefix:** `/api/v1/metrics`

Aggregation queries for the UI. Cached in Redis (5-min TTL).

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/metrics` | Time-series (hour/day/week/month) |
| GET | `/metrics/failures` | Low-scoring queries |
| GET | `/metrics/compare` | Model/retriever comparison |

### 4. Alerting Service
**Route prefix:** `/api/v1/alerts`

Configurable metric thresholds. Background task checks every 60s.

| Method | Path | Purpose |
|--------|------|---------|
| POST | `/alerts/rules` | Create rule |
| GET | `/alerts/rules` | List rules |
| DELETE | `/alerts/rules/{id}` | Delete rule |
| PATCH | `/alerts/rules/{id}/toggle` | Enable/disable |
| GET | `/alerts/events` | List triggered alerts |
| PATCH | `/alerts/events/{id}/acknowledge` | Mark as seen |

### 5. Milvus Service
**Route prefix:** `/api/v1/milvus`

Browse and sync external Milvus data.

| Method | Path | Purpose |
|--------|------|---------|
| GET | `/milvus/health` | Connection status |
| GET | `/milvus/collections` | List grouped by tenant |
| GET | `/milvus/collections/{name}/schema` | Fields + count |
| POST | `/milvus/search` | Test search |
| POST | `/milvus/sync` | Sync conversations to dashboard |

### 6. Worker
`backend/workers/evaluation_worker.py` — standalone process that reads the Redis queue and runs evaluations. For high-throughput scenarios.

---

## Frontend Pages

### Overview
- 4 summary stat cards (faithfulness, answer relevance, context relevance, total queries)
- Time-series line chart of all metrics
- Granularity toggle: hourly / daily / weekly / monthly

### Queries
- Paginated list of interactions
- Filter by model
- Click a row → detail panel with full query, answer, retrieved chunks, all scores

### Failures
- Filter by metric + threshold
- Table of low-scoring queries
- Shows all metric scores per row

### Compare
- Bar chart comparing models × retrievers
- Table with all metrics + query count + avg latency

### Alerts
- Create alert rules (metric, operator, threshold, window, cooldown)
- Enable/disable rules
- View triggered events
- Acknowledge alerts

### Explorer (Milvus integration)
- Left sidebar: tenant tree view — expand to see bots
- Right: schema viewer + test search box
- **Sync button** per tenant or per bot → pulls chat history, re-retrieves docs, logs + evaluates

---

## Database Schema

### `rag_interactions`
| Column | Type | Purpose |
|--------|------|---------|
| `id` | UUID (PK) | |
| `query` | TEXT | User question |
| `retrieved_documents` | JSON | Array of `{content, source, score, metadata}` |
| `context` | TEXT | Final context sent to LLM |
| `generated_answer` | TEXT | LLM output |
| `ground_truth` | TEXT NULL | Optional reference answer |
| `model_name` | VARCHAR(255) | LLM identifier |
| `retriever_name` | VARCHAR(255) | Retriever identifier |
| `latency_ms` | INTEGER | Total pipeline time |
| `metadata` | JSON NULL | Free-form tags (tenant_id, session_id, etc.) |
| `created_at` | TIMESTAMP | |

**Indexes:** `created_at`, `(model_name, retriever_name)`

### `evaluation_results`
| Column | Type | Purpose |
|--------|------|---------|
| `id` | UUID (PK) | |
| `interaction_id` | UUID (FK, unique) | Links to `rag_interactions.id` |
| `faithfulness` | FLOAT NULL | 0.0 - 1.0 |
| `answer_relevance` | FLOAT NULL | 0.0 - 1.0 |
| `context_relevance` | FLOAT NULL | 0.0 - 1.0 |
| `answer_correctness` | FLOAT NULL | 0.0 - 1.0 (if ground truth present) |
| `overall_score` | FLOAT NULL | mean of above |
| `evaluation_metadata` | JSON NULL | Debug info |
| `evaluated_at` | TIMESTAMP | |

### `alert_rules`
| Column | Type | Purpose |
|--------|------|---------|
| `id`, `name`, `metric`, `operator`, `threshold`, `window_minutes`, `model_name`, `retriever_name`, `enabled`, `cooldown_minutes`, `created_at` | | |

### `alert_events`
| Column | Type | Purpose |
|--------|------|---------|
| `id`, `rule_id`, `metric_value`, `message`, `acknowledged`, `triggered_at` | | |

---

## Evaluation Metrics

All metrics are **computed locally** using `sentence-transformers/all-MiniLM-L6-v2`. No external API calls for evaluation.

### Faithfulness
*"Is the answer grounded in the retrieved chunks?"*

For each sentence in the answer, check if **any** retrieved chunk supports it (cosine similarity > 0.32).
Score = supported sentences / total sentences.

### Answer Relevance
*"Does the answer address the query?"*

Cosine similarity between query and answer embeddings.

### Context Relevance
*"Were useful docs retrieved?"*

Average cosine similarity between query and each retrieved chunk.

### Answer Correctness (optional)
*"Does it match the known correct answer?"*

Combines embedding similarity (60%) and token F1 (40%) vs ground truth. Only computed if `ground_truth` was logged.

### Non-RAG Turn Filter

Turns that aren't real RAG queries are detected and get `null` metrics (excluded from averages):
- Greetings: "hi", "hello", "thanks"
- PII collection: "John, john@gmail.com, 1234567"
- Refusals: "I don't have information about..."
- Chitchat: "who is your father?"

This keeps failure explorer clean — only real RAG failures show up.

### Score Interpretation (cosine scale)

| Raw cosine | Interpretation |
|-----------|---------------|
| 0.0 - 0.15 | Unrelated |
| 0.15 - 0.30 | Loosely related |
| 0.30 - 0.50 | Related (normal for chat-RAG) |
| 0.50 - 0.70 | Strongly related |
| 0.70+ | Near-paraphrase |

---

## API Reference

All endpoints under `/api/v1/`. If `RAGEVAL_API_KEY` is set, all requests need header `X-API-Key: <key>`.

### Log an interaction
```http
POST /api/v1/log
Content-Type: application/json

{
  "query": "What loans does TECU offer?",
  "retrieved_documents": [
    {"content": "TECU offers...", "source": "loans.pdf", "score": 0.89}
  ],
  "context": "TECU offers several loan types...",
  "generated_answer": "TECU provides character loans, mortgage loans...",
  "ground_truth": null,
  "model_name": "gpt-4o",
  "retriever_name": "milvus:rag_collection",
  "latency_ms": 450,
  "metadata": {"tenant_id": "TNT-...", "session_id": "sess_..."}
}
```

### Get metrics
```http
GET /api/v1/metrics?granularity=day&date_from=2026-01-01&model_name=gpt-4o
```

### Get failures
```http
GET /api/v1/metrics/failures?metric=faithfulness&threshold=0.5&limit=50
```

### Compare models
```http
GET /api/v1/metrics/compare?model_names=gpt-4o,qwen-2.5
```

### Create alert rule
```http
POST /api/v1/alerts/rules
{
  "name": "Low Faithfulness",
  "metric": "faithfulness",
  "operator": "lt",
  "threshold": 0.7,
  "window_minutes": 60,
  "cooldown_minutes": 30
}
```

### Sync Milvus tenant
```http
POST /api/v1/milvus/sync
{
  "tenant_id": "TNT-20260406-JTHJ3D2G",
  "bot_id": null,
  "model_name": "gpt-4o",
  "top_k": 5
}
```

Full schema at http://localhost:8000/docs (Swagger UI).

---

## Configuration

All config via `.env` with `RAGEVAL_` prefix:

```
# Database
RAGEVAL_DATABASE_URL=postgresql+asyncpg://rageval:rageval@localhost:5432/rageval
RAGEVAL_DATABASE_URL_SYNC=postgresql://rageval:rageval@localhost:5432/rageval

# Redis
RAGEVAL_REDIS_URL=redis://localhost:6379/0

# Auth (for remote access)
RAGEVAL_API_KEY=              # generate via: python -c "import secrets; print(secrets.token_urlsafe(32))"

# Alerting
RAGEVAL_ALERT_CHECK_INTERVAL_SECONDS=60
RAGEVAL_ALERT_WEBHOOK_URL=    # optional

# Milvus Explorer
RAGEVAL_MILVUS_HOST=10.0.3.55
RAGEVAL_MILVUS_PORT=19530
RAGEVAL_MILVUS_USER=           # blank if no auth
RAGEVAL_MILVUS_PASSWORD=
RAGEVAL_MILVUS_EMBEDDING_MODEL=text-embedding-3-large
RAGEVAL_MILVUS_EMBEDDING_DIM=2048

# OpenAI (for Milvus query embedding)
RAGEVAL_OPENAI_API_KEY=sk-...
RAGEVAL_OPENAI_BASE_URL=       # optional, for Azure/custom endpoints

# CORS
RAGEVAL_CORS_ORIGINS=["http://localhost:3000","http://localhost:5173"]

# Debug
RAGEVAL_DEBUG=false
```

---

## Integration Options

### Option 1 — HTTP POST (any language)

```python
import httpx
httpx.post("http://dashboard-host:8000/api/v1/log",
    headers={"X-API-Key": "your-key"},
    json={
        "query": "...",
        "retrieved_documents": [...],
        "context": "...",
        "generated_answer": "...",
        "model_name": "gpt-4o",
        "retriever_name": "milvus",
        "latency_ms": 450
    })
```

### Option 2 — Python SDK

```python
from sdk.client import RAGEvalClient

client = RAGEvalClient(
    base_url="http://dashboard-host:8000",
    api_key="your-key",
    auto_evaluate=True,
)

client.log(query=..., retrieved_documents=..., ...)
```

### Option 3 — Decorator

```python
@client.trace(model_name="gpt-4o", retriever_name="milvus-hnsw")
def rag_pipeline(query: str) -> dict:
    docs = retriever.search(query)
    context = "\n".join(d.content for d in docs)
    answer = llm.generate(context + query)
    return {
        "retrieved_documents": [{"content": d.content, "source": d.source, "score": d.score} for d in docs],
        "context": context,
        "generated_answer": answer,
    }

rag_pipeline("What loans do you offer?")  # auto-logs + auto-evaluates
```

### Option 4 — LangChain callback

```python
from sdk.client import RAGEvalClient, RAGEvalLangChainCallback

callback = RAGEvalLangChainCallback(client, retriever_name="faiss")
qa_chain = RetrievalQA.from_chain_type(llm=llm, retriever=retriever, callbacks=[callback])
```

### Option 5 — Passive sync (no code changes)

Use the Milvus Explorer or CLI script. See [Milvus Integration](#milvus-integration).

---

## Milvus Integration

### Use cases

- **Browse** all collections grouped by tenant
- **Test search** against any collection
- **Sync** historical conversations into the dashboard for evaluation

### Setup

1. Fill in `RAGEVAL_MILVUS_*` and `RAGEVAL_OPENAI_*` in `.env`
2. Open the **Explorer** page
3. Sidebar shows all tenants; expand to see bots

### Explorer features

- Tenant tree (collections automatically grouped by `TNT_*` / `BOT_*` suffixes)
- Schema viewer (field names, types, dimensions)
- Test search box (embeds query with OpenAI, searches Milvus)
- Sync button per tenant / per bot

### Sync algorithm

1. Read `conversations_TNT_*` collection → get all sessions
2. For each session's `recent_messages`:
   - Extract user → assistant turn pairs
   - Dedup against already-synced turns (by `session_id + timestamp`)
3. For each new turn:
   - Find matching `rag_*_bot_*` collection
   - Re-query with OpenAI-embedded query
   - Store `rag_interaction` + `evaluation_result`

**Safe to re-run** — idempotent due to dedup.

### CLI alternative

```powershell
# One-shot
python scripts/sync_from_milvus.py --tenant TNT-20260406-JTHJ3D2G

# Continuous (polls every 60s)
python scripts/sync_from_milvus.py --tenant TNT-20260406-JTHJ3D2G --watch
```

---

## The Sync Workflow

Detailed flow for a single tenant:

```
User clicks Sync in UI
    │
    ▼
POST /api/v1/milvus/sync { tenant_id, bot_id?, top_k }
    │
    ▼
Connect to Milvus 10.0.3.55:19530
    │
    ▼
Load conversations_TNT_<id> collection
    │
    ▼
Query all rows (metadata, created_at)
    │
    ▼
Get existing dedup keys from Postgres (session_id, turn_timestamp)
    │
    ▼
For each session in Milvus:
    │
    ├─ Parse metadata.recent_messages JSON
    ├─ Extract (user, assistant) turn pairs
    │
    └─ For each turn:
        ├─ If non-RAG (greeting/PII/refusal) → log, skip eval
        ├─ If already in DB → skip (dedup)
        │
        └─ Otherwise:
            ├─ Find matching rag_*_bot_* collection
            ├─ Embed query via OpenAI text-embedding-3-large
            ├─ Search Milvus → get top_k chunks
            ├─ INSERT rag_interactions row
            ├─ Run metrics engine (local sentence-transformers)
            ├─ INSERT evaluation_results row
            └─ Commit
    │
    ▼
Return { logged, duplicates, skipped, errors }
```

---

## Deployment

### Local (recommended for testing)

Run everything on your laptop. Docker for Postgres/Redis, native Python for backend, Vite for frontend.

```powershell
docker compose up -d postgres redis
uvicorn backend.main:app --reload           # terminal 1
cd frontend; npm run dev                    # terminal 2
```

### All-in-Docker

```powershell
docker compose up --build
```

Starts: postgres, redis, backend (FastAPI), worker (eval consumer), frontend (nginx).

Access:
- Dashboard: http://localhost:5173
- Backend API: http://localhost:8000

### Remote server (production)

On the server:

```bash
git clone <repo>
cd RAG_eval
cp .env.example .env
# Edit .env: set RAGEVAL_API_KEY=<strong-random-key>
docker compose up -d
```

Access:
- Via IP: `http://<server-ip>:5173`
- Via SSH tunnel: `ssh -L 5173:localhost:5173 -L 8000:localhost:8000 user@server`
- Via Cloudflare tunnel / ngrok for public access

### Network architectures

| Setup | Pros | Cons |
|-------|------|------|
| Dashboard local, RAG remote | Quick, no server changes | Need tunnel for RAG to reach dashboard |
| Dashboard on RAG server | Production-ready | Needs server access |
| Dashboard on VPS | Multi-source monitoring | Extra infra cost |

---

## Troubleshooting

### "Connection timeout expired" (Postgres)
Docker Postgres not running. Fix:
```powershell
docker ps
docker compose up -d postgres redis
```
Use `127.0.0.1` instead of `localhost` in pgAdmin.

### "Dimension mismatch" (Milvus search)
`RAGEVAL_MILVUS_EMBEDDING_MODEL` / `_DIM` don't match the Milvus collection. Ask which embedding model was used to index the data.

### `.env` changes not picked up
Uvicorn's `--reload` only watches `.py` files. Fully stop (Ctrl+C) and restart after editing `.env`.

### Evaluations not running
Check backend logs. Common causes:
- sentence-transformers failed to download the model (no internet first time)
- HF rate limit → set `HF_TOKEN` env var
- Evaluation timed out on a very long answer

Run batch eval manually:
```
POST /api/v1/evaluate/batch { "interaction_ids": [], "reevaluate": false }
```

### All scores showing 0%
Either:
- You're evaluating non-RAG turns (greetings/refusals) — they're now filtered automatically
- Embedding model mismatch — different models give incomparable scores
- Threshold too strict — lower in `metrics.py` if needed

### Can't access dashboard from remote machine
- Set `RAGEVAL_CORS_ORIGINS=["*"]` in `.env`
- Open firewall for ports 8000 and 5173
- Set `RAGEVAL_API_KEY` before exposing publicly

---

## Cost Estimates

### Storage (Postgres)
- ~6 KB per logged interaction
- 1M turns = ~6 GB
- Redis: negligible (auto-expiring cache)

### Evaluation
- **Free** — uses local sentence-transformers model

### Milvus sync (OpenAI embeddings for re-retrieval)
- ~$0.000004 per query embedding (text-embedding-3-large)
- 1,000 turns synced = ~$0.004
- 100,000 turns synced = ~$0.40

### Optional LLM-as-judge (future feature)
- ~$0.0001 per evaluation with GPT-4o-mini
- 1,000 evals = ~$0.10

---

## Roadmap

### Phase 1: MVP ✅ Complete
- [x] Logging, evaluation, dashboard, alerting
- [x] React UI with 6 pages
- [x] Milvus browse + sync
- [x] Async worker queue
- [x] Docker deployment
- [x] Python SDK + examples

### Phase 2: Production hardening
- [ ] Alembic migrations (currently auto-create)
- [ ] JWT / OAuth auth (currently just API key)
- [ ] Rate limiting on ingestion
- [ ] Prometheus metrics export
- [ ] Webhook notifications (Slack, email, PagerDuty)
- [ ] Full pagination on all list endpoints
- [ ] CSV/JSON export of any view
- [ ] Data retention policy (auto-delete old)

### Phase 3: Advanced features
- [ ] LLM-as-judge evaluation mode
- [ ] Custom metric plugins (user-defined evaluators)
- [ ] A/B testing framework
- [ ] Embedding drift detection
- [ ] Human annotation UI (HITL evaluation)
- [ ] Cost tracking per model/query
- [ ] Real-time streaming updates (WebSocket)
- [ ] Multi-tenant SaaS mode

---

## License

MIT (or whatever applies to your project).

---

## Contact / Support

- Issues: (your repo URL)
- Internal Slack: (channel)
