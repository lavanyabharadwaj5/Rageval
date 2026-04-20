# RAG Eval Dashboard — Architecture & Design

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        RAG Eval Dashboard                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌──────────┐    ┌───────────────────────────────────────────────┐  │
│  │ Frontend  │    │              FastAPI Backend                  │  │
│  │  (React)  │◄──►│                                               │  │
│  │  :5173    │    │  ┌─────────┐ ┌────────────┐ ┌────────────┐  │  │
│  └──────────┘    │  │Logging  │ │Evaluation  │ │ Dashboard  │  │  │
│                   │  │Service  │ │Service     │ │ Service    │  │  │
│                   │  │         │ │            │ │            │  │  │
│                   │  │POST /log│ │POST /eval  │ │GET /metrics│  │  │
│                   │  └────┬────┘ └─────┬──────┘ └─────┬──────┘  │  │
│                   │       │            │              │          │  │
│                   │  ┌────┴────┐ ┌─────┴──────┐ ┌────┴───────┐  │  │
│                   │  │Alerting │ │  Metrics   │ │   Cache    │  │  │
│                   │  │Service  │ │  Engine    │ │  (Redis)   │  │  │
│                   │  └────┬────┘ └─────┬──────┘ └────┬───────┘  │  │
│                   │       │            │              │          │  │
│                   └───────┼────────────┼──────────────┼──────────┘  │
│                           │            │              │             │
│  ┌────────────────────────┼────────────┼──────────────┼──────────┐  │
│  │                   Storage Layer                               │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌────────────────────┐  │  │
│  │  │  PostgreSQL   │  │    Redis     │  │  Eval Worker       │  │  │
│  │  │              │  │   (Queue +   │  │  (Async processor) │  │  │
│  │  │ interactions │  │    Cache)    │  │                    │  │  │
│  │  │ eval_results │  │              │  │  Polls Redis queue │  │  │
│  │  │ alert_rules  │  │              │  │  Runs metrics      │  │  │
│  │  │ alert_events │  │              │  │  Checks alerts     │  │  │
│  │  └──────────────┘  └──────────────┘  └────────────────────┘  │  │
│  └───────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
```

## Database Schema

```
┌──────────────────────────┐       ┌──────────────────────────┐
│    rag_interactions      │       │    evaluation_results    │
├──────────────────────────┤       ├──────────────────────────┤
│ id           UUID PK     │──┐    │ id              UUID PK  │
│ query        TEXT         │  │    │ interaction_id  UUID FK  │◄─┐
│ retrieved_documents JSON  │  └───►│ faithfulness    FLOAT    │   │
│ context      TEXT         │       │ answer_relevance FLOAT   │   │
│ generated_answer TEXT     │       │ context_relevance FLOAT  │   │
│ ground_truth TEXT NULL    │       │ answer_correctness FLOAT │   │
│ model_name   VARCHAR(255) │       │ overall_score   FLOAT    │   │
│ retriever_name VARCHAR    │       │ evaluation_metadata JSON │   │
│ latency_ms   INTEGER     │       │ evaluated_at   TIMESTAMP │   │
│ metadata     JSON NULL    │       └──────────────────────────┘   │
│ created_at   TIMESTAMP   │                                      │
└──────────────────────────┘                                      │
                                                                   │
┌──────────────────────────┐       ┌──────────────────────────┐   │
│      alert_rules         │       │     alert_events         │   │
├──────────────────────────┤       ├──────────────────────────┤   │
│ id           UUID PK     │──┐    │ id            UUID PK    │   │
│ name         VARCHAR(255) │  │    │ rule_id       UUID FK    │◄──┘
│ metric       VARCHAR(100) │  └───►│ metric_value  FLOAT      │
│ operator     VARCHAR(10)  │       │ message       TEXT        │
│ threshold    FLOAT        │       │ acknowledged  BOOLEAN     │
│ window_minutes INTEGER    │       │ triggered_at  TIMESTAMP   │
│ model_name   VARCHAR NULL │       └──────────────────────────┘
│ retriever_name VARCHAR NULL│
│ enabled      BOOLEAN      │
│ cooldown_minutes INTEGER  │
│ created_at   TIMESTAMP    │
└──────────────────────────┘

Indexes:
  - ix_interactions_created_at        (time-series queries)
  - ix_interactions_model_retriever   (filtering)
  - ix_eval_scores                    (faithfulness, answer_relevance, context_relevance)
  - ix_eval_evaluated_at              (time-series)
  - ix_eval_overall_score             (failure detection)
  - ix_alert_events_triggered_at      (recent alerts)
```

## Evaluation Pipeline

```
  RAG Query → Log Interaction → Queue Evaluation → Worker Picks Up
                    │                                      │
                    ▼                                      ▼
              PostgreSQL                          Metrics Engine
              (raw data)                                   │
                                                    ┌──────┴──────┐
                                                    │             │
                                              Faithfulness  Answer Relevance
                                              (NLI-based)   (Embedding sim)
                                                    │             │
                                              Context Rel.  Answer Correctness
                                              (Doc-query    (GT comparison)
                                               similarity)
                                                    │
                                                    ▼
                                            Store EvalResult
                                                    │
                                                    ▼
                                            Check Alert Rules
                                                    │
                                              Fire if threshold
                                               breached
```

### Metrics Implementation

| Metric | Method | Range |
|--------|--------|-------|
| **Faithfulness** | Semantic similarity between each answer sentence and full context. Fraction of sentences with sim > 0.45 | 0.0 - 1.0 |
| **Answer Relevance** | Cosine similarity between query and answer embeddings | 0.0 - 1.0 |
| **Context Relevance** | Average cosine similarity between query and each retrieved chunk | 0.0 - 1.0 |
| **Answer Correctness** | 60% embedding similarity + 40% token F1 vs ground truth | 0.0 - 1.0 |
| **Overall Score** | Mean of all available metrics | 0.0 - 1.0 |

Embedding model: `all-MiniLM-L6-v2` (sentence-transformers, open-source)

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/v1/log` | Log a RAG interaction |
| GET | `/api/v1/log/interactions` | List interactions (filterable) |
| GET | `/api/v1/log/interactions/{id}` | Get single interaction |
| GET | `/api/v1/log/stats` | Logging statistics |
| POST | `/api/v1/evaluate` | Evaluate single interaction |
| POST | `/api/v1/evaluate/batch` | Batch evaluate interactions |
| POST | `/api/v1/evaluate/queue` | Queue async evaluation |
| GET | `/api/v1/metrics` | Time-series aggregated metrics |
| GET | `/api/v1/metrics/failures` | Low-score queries |
| GET | `/api/v1/metrics/compare` | Model/retriever comparison |
| POST | `/api/v1/alerts/rules` | Create alert rule |
| GET | `/api/v1/alerts/rules` | List alert rules |
| DELETE | `/api/v1/alerts/rules/{id}` | Delete alert rule |
| PATCH | `/api/v1/alerts/rules/{id}/toggle` | Enable/disable rule |
| GET | `/api/v1/alerts/events` | List alert events |
| PATCH | `/api/v1/alerts/events/{id}/acknowledge` | Acknowledge alert |
| GET | `/api/v1/models` | List available models/retrievers |
| GET | `/health` | Health check |

## Dashboard Pages

1. **Overview** — Summary stats + time-series charts (faithfulness, relevance, correctness over time)
2. **Query Explorer** — Browse interactions, inspect docs + answers + scores in detail panel
3. **Failure Explorer** — Filter by metric threshold, find hallucinations and low-quality answers
4. **Model Comparison** — Side-by-side bar charts and table comparing models/retrievers
5. **Alerts** — Create/manage alert rules, view triggered events, acknowledge alerts

## Implementation Plan

### Phase 1: MVP (Current)
- [x] PostgreSQL schema with proper indexes
- [x] Logging service (POST /log, GET interactions)
- [x] Evaluation engine (sentence-transformers based)
- [x] Synchronous + async (queue-based) evaluation
- [x] Dashboard API (metrics, failures, comparison)
- [x] Alerting system (rules, events, periodic checker)
- [x] React dashboard (5 pages)
- [x] Redis caching for metrics queries
- [x] Docker Compose deployment
- [x] Seed script for testing

### Phase 2: Production Hardening
- [ ] Alembic migrations (instead of auto-create)
- [ ] Authentication/authorization (API keys, JWT)
- [ ] Rate limiting on ingestion endpoint
- [ ] Prometheus metrics export
- [ ] Webhook notifications for alerts (Slack, email)
- [ ] Pagination on all list endpoints
- [ ] Export to CSV/JSON

### Phase 3: Advanced Features
- [ ] Custom metric plugins (bring your own evaluator)
- [ ] A/B testing framework for models
- [ ] Embedding drift detection (vector DB integration)
- [ ] Annotation UI (human-in-the-loop evaluation)
- [ ] SDK/client library for Python (auto-instrument RAG pipelines)
- [ ] Cost tracking per model/query

## Quick Start

```bash
# 1. Start infrastructure
docker compose up -d postgres redis

# 2. Install backend
pip install -r requirements.txt

# 3. Run backend
uvicorn backend.main:app --reload

# 4. Run eval worker (separate terminal)
python -m backend.workers.evaluation_worker

# 5. Install and run frontend
cd frontend && npm install && npm run dev

# 6. Seed test data
python scripts/seed_data.py
```

Or with Docker Compose (all-in-one):
```bash
docker compose up --build
python scripts/seed_data.py
```
