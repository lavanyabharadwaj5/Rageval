"""Logging service - ingests RAG interaction data."""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from backend.shared.db.database import get_db
from backend.shared.schemas.api_schemas import (
    InteractionDetail,
    LogInteractionRequest,
    LogInteractionResponse,
    EvaluationScores,
)
from backend.shared.schemas.models import RAGInteraction, EvaluationResult

router = APIRouter(prefix="/log", tags=["logging"])


@router.post("", response_model=LogInteractionResponse)
async def log_interaction(
    request: LogInteractionRequest,
    db: AsyncSession = Depends(get_db),
):
    """Log a RAG interaction (query + retrieved docs + answer)."""
    interaction = RAGInteraction(
        query=request.query,
        retrieved_documents=[doc.model_dump() for doc in request.retrieved_documents],
        context=request.context,
        generated_answer=request.generated_answer,
        ground_truth=request.ground_truth,
        model_name=request.model_name,
        retriever_name=request.retriever_name,
        latency_ms=request.latency_ms,
        metadata_=request.metadata,
    )
    db.add(interaction)
    await db.flush()
    return LogInteractionResponse(id=interaction.id, created_at=interaction.created_at)


@router.get("/interactions", response_model=list[InteractionDetail])
async def list_interactions(
    model_name: Optional[str] = None,
    retriever_name: Optional[str] = None,
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    """List logged interactions with optional filters."""
    stmt = select(RAGInteraction).order_by(RAGInteraction.created_at.desc())

    if model_name:
        stmt = stmt.where(RAGInteraction.model_name == model_name)
    if retriever_name:
        stmt = stmt.where(RAGInteraction.retriever_name == retriever_name)

    stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    interactions = result.scalars().all()

    return [
        InteractionDetail(
            id=i.id,
            query=i.query,
            retrieved_documents=i.retrieved_documents,
            context=i.context,
            generated_answer=i.generated_answer,
            ground_truth=i.ground_truth,
            model_name=i.model_name,
            retriever_name=i.retriever_name,
            latency_ms=i.latency_ms,
            metadata=i.metadata_,
            created_at=i.created_at,
            scores=EvaluationScores(
                faithfulness=i.evaluation.faithfulness,
                answer_relevance=i.evaluation.answer_relevance,
                context_relevance=i.evaluation.context_relevance,
                answer_correctness=i.evaluation.answer_correctness,
                overall_score=i.evaluation.overall_score,
            )
            if i.evaluation
            else None,
            evaluated_at=i.evaluation.evaluated_at if i.evaluation else None,
        )
        for i in interactions
    ]


@router.get("/interactions/{interaction_id}", response_model=InteractionDetail)
async def get_interaction(
    interaction_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get a single interaction by ID."""
    result = await db.execute(
        select(RAGInteraction).where(RAGInteraction.id == interaction_id)
    )
    interaction = result.scalar_one_or_none()
    if not interaction:
        raise HTTPException(status_code=404, detail="Interaction not found")

    return InteractionDetail(
        id=interaction.id,
        query=interaction.query,
        retrieved_documents=interaction.retrieved_documents,
        context=interaction.context,
        generated_answer=interaction.generated_answer,
        ground_truth=interaction.ground_truth,
        model_name=interaction.model_name,
        retriever_name=interaction.retriever_name,
        latency_ms=interaction.latency_ms,
        metadata=interaction.metadata_,
        created_at=interaction.created_at,
        scores=EvaluationScores(
            faithfulness=interaction.evaluation.faithfulness,
            answer_relevance=interaction.evaluation.answer_relevance,
            context_relevance=interaction.evaluation.context_relevance,
            answer_correctness=interaction.evaluation.answer_correctness,
            overall_score=interaction.evaluation.overall_score,
        )
        if interaction.evaluation
        else None,
        evaluated_at=interaction.evaluation.evaluated_at if interaction.evaluation else None,
    )


@router.get("/stats")
async def get_logging_stats(db: AsyncSession = Depends(get_db)):
    """Get basic logging statistics."""
    total = await db.execute(select(func.count(RAGInteraction.id)))
    models = await db.execute(select(RAGInteraction.model_name).distinct())
    retrievers = await db.execute(select(RAGInteraction.retriever_name).distinct())

    return {
        "total_interactions": total.scalar() or 0,
        "models": [m[0] for m in models.all()],
        "retrievers": [r[0] for r in retrievers.all()],
    }
