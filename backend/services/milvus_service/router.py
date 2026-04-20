"""Milvus Explorer - browse collections and run test queries."""

import re
import json
import hashlib
import time
from typing import Optional
from collections import defaultdict

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.shared.db.database import get_session
from backend.shared.schemas.models import RAGInteraction, EvaluationResult
from backend.services.evaluation_service.metrics import EvalInput, get_metrics_engine
from sqlalchemy import select

from backend.shared.config.settings import get_settings

router = APIRouter(prefix="/milvus", tags=["milvus"])
settings = get_settings()

_connected = False
_embedder = None
_openai_client = None


def _connect():
    """Lazy-connect to Milvus."""
    global _connected
    if _connected:
        return
    from pymilvus import connections
    kwargs = {"host": settings.milvus_host, "port": settings.milvus_port}
    if settings.milvus_user:
        kwargs["user"] = settings.milvus_user
        kwargs["password"] = settings.milvus_password
    connections.connect(alias="default", **kwargs)
    _connected = True


def _is_openai_model(name: str) -> bool:
    return name.startswith("openai:") or name.startswith("text-embedding-")


def _embed(text: str) -> list[float]:
    """Embed a query using the configured model (sentence-transformers or OpenAI)."""
    global _embedder, _openai_client
    model = settings.milvus_embedding_model

    if _is_openai_model(model):
        model_name = model.replace("openai:", "")
        if _openai_client is None:
            from openai import OpenAI
            if not settings.openai_api_key:
                raise RuntimeError("OpenAI model configured but RAGEVAL_OPENAI_API_KEY is not set")
            kwargs = {"api_key": settings.openai_api_key}
            if settings.openai_base_url:
                kwargs["base_url"] = settings.openai_base_url
            _openai_client = OpenAI(**kwargs)
        params = {"model": model_name, "input": text}
        if settings.milvus_embedding_dim:
            params["dimensions"] = settings.milvus_embedding_dim
        resp = _openai_client.embeddings.create(**params)
        return resp.data[0].embedding

    # sentence-transformers
    if _embedder is None:
        from sentence_transformers import SentenceTransformer
        _embedder = SentenceTransformer(model)
    return _embedder.encode(text).tolist()


def _parse_collection_name(name: str) -> dict:
    """Extract tenant + bot + kind from collection name."""
    lower = name.lower()
    kind = "rag" if lower.startswith("rag_") else "conversations" if lower.startswith("conversations_") else "other"

    # Match patterns: rag_tnt_<id>_bot_<id>  OR  conversations_TNT_<id>
    m = re.search(r"tnt[_-]?([a-z0-9_]+?)(?:_bot[_-]?([a-z0-9_]+))?$", lower)
    tenant = None
    bot = None
    if m:
        tenant = "TNT_" + m.group(1).upper()
        if m.group(2):
            bot = "BOT_" + m.group(2).upper()
    return {"kind": kind, "tenant": tenant, "bot": bot}


@router.get("/health")
async def milvus_health():
    try:
        _connect()
        from pymilvus import utility
        cols = utility.list_collections()
        return {"connected": True, "host": settings.milvus_host, "total_collections": len(cols)}
    except Exception as e:
        return {"connected": False, "error": str(e)}


@router.get("/collections")
async def list_collections():
    """List all collections grouped by tenant."""
    try:
        _connect()
        from pymilvus import utility, Collection

        names = utility.list_collections()
        tenants = defaultdict(lambda: {"rag_collections": [], "conversations_collection": None, "total_entities": 0})
        ungrouped = []

        for name in names:
            meta = _parse_collection_name(name)
            try:
                col = Collection(name)
                count = col.num_entities
            except Exception:
                count = 0

            entry = {"name": name, "count": count, "bot": meta["bot"]}

            if meta["tenant"]:
                if meta["kind"] == "rag":
                    tenants[meta["tenant"]]["rag_collections"].append(entry)
                elif meta["kind"] == "conversations":
                    tenants[meta["tenant"]]["conversations_collection"] = entry
                tenants[meta["tenant"]]["total_entities"] += count
            else:
                ungrouped.append(entry)

        return {
            "tenants": [
                {"tenant_id": k, **v} for k, v in sorted(tenants.items())
            ],
            "ungrouped": ungrouped,
            "total_collections": len(names),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Milvus error: {e}")


@router.get("/collections/{name}/schema")
async def get_schema(name: str):
    """Get schema and stats for a single collection."""
    try:
        _connect()
        from pymilvus import Collection
        col = Collection(name)
        col.load()
        fields = []
        for f in col.schema.fields:
            fields.append({
                "name": f.name,
                "dtype": str(f.dtype),
                "params": dict(f.params) if f.params else {},
                "is_primary": f.is_primary,
            })
        return {
            "name": name,
            "count": col.num_entities,
            "fields": fields,
            "description": col.description or "",
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Milvus error: {e}")


class SearchRequest(BaseModel):
    collection: str
    query: str
    top_k: int = 5
    vector_field: str = "embedding"
    output_fields: list[str] = ["content", "source"]


class SyncRequest(BaseModel):
    tenant_id: str  # e.g., TNT-20260406-JTHJ3D2G
    bot_id: Optional[str] = None  # if set, only sync this bot
    model_name: str = "gpt-4o"
    top_k: int = 5


def _chatbot_to_rag_collection(chatbot_id: str, tenant_id: str) -> Optional[str]:
    from pymilvus import utility
    tid = tenant_id.lower().replace("-", "_")
    bid = chatbot_id.lower().replace("-", "_")
    for name in utility.list_collections():
        if name.startswith("rag_") and tid in name.lower() and bid in name.lower():
            return name
    return None


def _retrieve_docs(collection_name: str, query: str, top_k: int = 5) -> list[dict]:
    from pymilvus import Collection
    col = Collection(collection_name)
    col.load()
    q_emb = _embed(query)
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


def _extract_turns(messages: list[dict]) -> list[tuple[str, str, str]]:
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


@router.post("/sync")
async def sync_from_milvus(req: SyncRequest):
    """Sync chat history from Milvus conversations_* into the eval dashboard."""
    try:
        _connect()
        from pymilvus import Collection, utility

        tenant_suffix = req.tenant_id.replace("-", "_").upper()
        conv_col_name = f"conversations_{tenant_suffix}"
        if conv_col_name not in utility.list_collections():
            raise HTTPException(status_code=404, detail=f"Not found: {conv_col_name}")

        col = Collection(conv_col_name)
        col.load()
        rows = col.query(expr="", limit=1000, output_fields=["metadata", "created_at"])

        engine = get_metrics_engine()
        logged = 0
        skipped = 0
        duplicates = 0
        errors = []

        async with get_session() as db:
            # Build set of already-synced (session_id, turn_timestamp) pairs
            existing_q = await db.execute(select(RAGInteraction.metadata_))
            existing_keys = set()
            for (meta_json,) in existing_q.all():
                if meta_json:
                    sid = meta_json.get("session_id")
                    ts = meta_json.get("turn_timestamp")
                    if sid and ts:
                        existing_keys.add((sid, ts))

            for row in rows:
                meta = row.get("metadata") or {}
                chatbot_id = meta.get("chatbot_id", "")
                if req.bot_id and chatbot_id != req.bot_id:
                    continue
                session_id = meta.get("session_id", "")
                tenant_id = meta.get("tenant_id", "") or req.tenant_id

                raw_msgs = meta.get("recent_messages") or "[]"
                try:
                    messages = json.loads(raw_msgs) if isinstance(raw_msgs, str) else raw_msgs
                except Exception:
                    continue

                turns = _extract_turns(messages)
                if not turns:
                    continue

                rag_col = _chatbot_to_rag_collection(chatbot_id, tenant_id)
                if not rag_col:
                    skipped += len(turns)
                    continue

                for query, answer, ts in turns:
                    # Skip already-synced turns
                    if (session_id, ts) in existing_keys:
                        duplicates += 1
                        continue
                    try:
                        t0 = time.perf_counter()
                        docs = _retrieve_docs(rag_col, query, top_k=req.top_k)
                        latency = int((time.perf_counter() - t0) * 1000)
                        context = "\n\n".join(d["content"] for d in docs)

                        interaction = RAGInteraction(
                            query=query,
                            retrieved_documents=docs,
                            context=context,
                            generated_answer=answer,
                            model_name=req.model_name,
                            retriever_name=f"milvus:{rag_col}",
                            latency_ms=latency,
                            metadata_={
                                "tenant_id": tenant_id,
                                "chatbot_id": chatbot_id,
                                "session_id": session_id,
                                "turn_timestamp": ts,
                            },
                        )
                        db.add(interaction)
                        await db.flush()

                        scores = engine.evaluate(EvalInput(
                            query=query, context=context,
                            generated_answer=answer, retrieved_documents=docs,
                        ))
                        db.add(EvaluationResult(
                            interaction_id=interaction.id,
                            faithfulness=scores.faithfulness,
                            answer_relevance=scores.answer_relevance,
                            context_relevance=scores.context_relevance,
                            answer_correctness=scores.answer_correctness,
                            overall_score=scores.overall_score,
                        ))
                        logged += 1
                    except Exception as e:
                        errors.append(f"{query[:40]}: {e}")

        return {
            "tenant_id": req.tenant_id,
            "bot_id": req.bot_id,
            "logged": logged,
            "skipped": skipped,
            "duplicates": duplicates,
            "errors": errors[:10],
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Sync error: {e}")


@router.post("/search")
async def search_collection(req: SearchRequest):
    """Run a semantic search against a collection (embeds the query locally)."""
    try:
        _connect()
        from pymilvus import Collection
        col = Collection(req.collection)
        col.load()

        q_emb = _embed(req.query)

        results = col.search(
            data=[q_emb],
            anns_field=req.vector_field,
            param={"metric_type": "COSINE", "params": {"ef": 64}},
            limit=req.top_k,
            output_fields=req.output_fields,
        )

        hits = []
        for h in results[0]:
            entity_fields = {f: h.entity.get(f) for f in req.output_fields}
            hits.append({
                "id": str(h.id),
                "score": float(h.score),
                **entity_fields,
            })
        return {"query": req.query, "collection": req.collection, "hits": hits}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Milvus search error: {e}")
