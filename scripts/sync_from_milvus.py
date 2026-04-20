"""
Passive sync: pull chat history from Milvus conversations_* collections,
re-retrieve docs from the corresponding rag_* collections, and log each
(query, docs, answer) turn to the eval dashboard.

Zero changes to the chat app, Java backend, or Python AI.

Usage:
    python scripts/sync_from_milvus.py                  # sync all tenants
    python scripts/sync_from_milvus.py --tenant TNT-20260406-JTHJ3D2G
    python scripts/sync_from_milvus.py --watch          # keep polling
"""

import argparse
import json
import os
import sys
import time
import hashlib
from typing import Optional

import httpx
from pymilvus import connections, Collection, utility
from dotenv import load_dotenv

load_dotenv()

# ── Config ──
MILVUS_HOST = os.getenv("RAGEVAL_MILVUS_HOST", "10.0.3.55")
MILVUS_PORT = os.getenv("RAGEVAL_MILVUS_PORT", "19530")
DASHBOARD_URL = os.getenv("RAGEVAL_DASHBOARD_URL", "http://localhost:8000")
DASHBOARD_API_KEY = os.getenv("RAGEVAL_API_KEY", "")
EMBEDDING_MODEL = os.getenv("RAGEVAL_MILVUS_EMBEDDING_MODEL", "text-embedding-3-large")
EMBEDDING_DIM = int(os.getenv("RAGEVAL_MILVUS_EMBEDDING_DIM", "2048"))
OPENAI_API_KEY = os.getenv("RAGEVAL_OPENAI_API_KEY")
MODEL_NAME_DEFAULT = os.getenv("RAGEVAL_CHAT_MODEL", "gpt-4o")

SEEN_FILE = ".sync_seen.json"  # remembers which turns we've already logged


# ── Embedding ──
_openai_client = None


def embed(text: str) -> list[float]:
    global _openai_client
    if EMBEDDING_MODEL.startswith("text-embedding-") or EMBEDDING_MODEL.startswith("openai:"):
        if _openai_client is None:
            from openai import OpenAI
            _openai_client = OpenAI(api_key=OPENAI_API_KEY)
        model = EMBEDDING_MODEL.replace("openai:", "")
        resp = _openai_client.embeddings.create(
            model=model, input=text, dimensions=EMBEDDING_DIM
        )
        return resp.data[0].embedding
    else:
        from sentence_transformers import SentenceTransformer
        m = SentenceTransformer(EMBEDDING_MODEL)
        return m.encode(text).tolist()


# ── State tracking ──
def load_seen() -> set[str]:
    if os.path.exists(SEEN_FILE):
        return set(json.load(open(SEEN_FILE)))
    return set()


def save_seen(seen: set[str]):
    json.dump(list(seen), open(SEEN_FILE, "w"))


def turn_hash(session_id: str, timestamp: str, query: str) -> str:
    return hashlib.md5(f"{session_id}|{timestamp}|{query}".encode()).hexdigest()


# ── Collection helpers ──
def chatbot_to_rag_collection(chatbot_id: str, tenant_id: str) -> Optional[str]:
    """Map 'BOT-20260406-LS45L8T5' + 'TNT-...' to the rag_* collection name."""
    tid = tenant_id.lower().replace("-", "_")
    bid = chatbot_id.lower().replace("-", "_")

    all_cols = utility.list_collections()
    for name in all_cols:
        if name.startswith("rag_") and tid in name.lower() and bid in name.lower():
            return name
    return None


def retrieve(collection_name: str, query: str, top_k: int = 5) -> list[dict]:
    col = Collection(collection_name)
    col.load()
    q_emb = embed(query)
    results = col.search(
        data=[q_emb],
        anns_field="embedding",
        param={"metric_type": "COSINE", "params": {"ef": 64}},
        limit=top_k,
        output_fields=["content", "source", "doc_type"],
    )
    docs = []
    for hit in results[0]:
        docs.append({
            "content": hit.entity.get("content") or "",
            "source": hit.entity.get("source") or "",
            "score": float(hit.score),
            "metadata": {"doc_type": hit.entity.get("doc_type")},
        })
    return docs


# ── Dashboard logging ──
def log_to_dashboard(payload: dict) -> bool:
    headers = {}
    if DASHBOARD_API_KEY:
        headers["X-API-Key"] = DASHBOARD_API_KEY
    try:
        r = httpx.post(f"{DASHBOARD_URL}/api/v1/log", json=payload, headers=headers, timeout=10)
        r.raise_for_status()
        return True
    except Exception as e:
        print(f"  ✗ log failed: {e}")
        return False


# ── Main sync logic ──
def extract_turns(messages: list[dict]) -> list[tuple[str, str, str]]:
    """Extract (user_query, assistant_answer, user_timestamp) pairs."""
    turns = []
    i = 0
    while i < len(messages) - 1:
        if messages[i].get("role") == "user" and messages[i + 1].get("role") == "assistant":
            q = (messages[i].get("content") or "").strip()
            a = (messages[i + 1].get("content") or "").strip()
            ts = messages[i].get("timestamp", "")
            if q and a:
                turns.append((q, a, ts))
            i += 2
        else:
            i += 1
    return turns


def sync_tenant(tenant_filter: Optional[str] = None):
    seen = load_seen()
    all_cols = utility.list_collections()
    conv_cols = [c for c in all_cols if c.startswith("conversations_")]
    if tenant_filter:
        needle = tenant_filter.lower().replace("-", "_")
        conv_cols = [c for c in conv_cols if needle in c.lower()]

    if not conv_cols:
        print("No conversations collections found for filter.")
        return

    total_logged = 0
    for conv_col in conv_cols:
        print(f"\n→ {conv_col}")
        col = Collection(conv_col)
        col.load()
        rows = col.query(
            expr="",
            limit=1000,
            output_fields=["metadata", "created_at"],
        )
        print(f"  {len(rows)} conversations")

        for row in rows:
            meta = row.get("metadata") or {}
            session_id = meta.get("session_id", "unknown")
            chatbot_id = meta.get("chatbot_id", "")
            tenant_id = meta.get("tenant_id", "")

            raw_msgs = meta.get("recent_messages") or "[]"
            try:
                messages = json.loads(raw_msgs) if isinstance(raw_msgs, str) else raw_msgs
            except Exception:
                continue

            turns = extract_turns(messages)
            if not turns:
                continue

            rag_col = chatbot_to_rag_collection(chatbot_id, tenant_id)
            if not rag_col:
                print(f"  ⚠ no rag collection for {chatbot_id} — skipping session")
                continue

            for query, answer, ts in turns:
                h = turn_hash(session_id, ts, query)
                if h in seen:
                    continue

                t0 = time.perf_counter()
                try:
                    docs = retrieve(rag_col, query, top_k=5)
                except Exception as e:
                    print(f"  ✗ retrieve error: {e}")
                    continue
                latency_ms = int((time.perf_counter() - t0) * 1000)
                context = "\n\n".join(d["content"] for d in docs)

                payload = {
                    "query": query,
                    "retrieved_documents": docs,
                    "context": context,
                    "generated_answer": answer,
                    "model_name": MODEL_NAME_DEFAULT,
                    "retriever_name": f"milvus:{rag_col}",
                    "latency_ms": latency_ms,
                    "metadata": {
                        "tenant_id": tenant_id,
                        "chatbot_id": chatbot_id,
                        "session_id": session_id,
                        "turn_timestamp": ts,
                    },
                }
                if log_to_dashboard(payload):
                    seen.add(h)
                    total_logged += 1
                    print(f"  ✓ {query[:60]!r}")

    save_seen(seen)
    print(f"\nDone. Logged {total_logged} new turns.")


# ── Entry ──
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant", help="Filter by tenant (e.g. TNT-20260406-JTHJ3D2G)")
    parser.add_argument("--watch", action="store_true", help="Poll every 60s")
    args = parser.parse_args()

    connections.connect(host=MILVUS_HOST, port=MILVUS_PORT)
    print(f"Connected to Milvus @ {MILVUS_HOST}:{MILVUS_PORT}")
    print(f"Dashboard: {DASHBOARD_URL}")
    print(f"Embedding: {EMBEDDING_MODEL} (dim={EMBEDDING_DIM})")

    if args.watch:
        while True:
            sync_tenant(args.tenant)
            print(f"\nSleeping 60s...")
            time.sleep(60)
    else:
        sync_tenant(args.tenant)


if __name__ == "__main__":
    main()
