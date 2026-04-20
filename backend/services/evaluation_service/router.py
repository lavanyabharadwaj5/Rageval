"""Evaluation service - runs RAGAS metrics on interactions."""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.shared.db.database import get_db
from backend.shared.schemas.api_schemas import (
    BatchEvaluateRequest,
    EvaluateRequest,
    EvaluationResponse,
    EvaluationScores,
)
from backend.shared.schemas.models import EvaluationResult, RAGInteraction
from backend.services.evaluation_service.metrics import EvalInput, get_metrics_engine

router = APIRouter(prefix="/evaluate", tags=["evaluation"])


async def _evaluate_interaction(
    interaction: RAGInteraction, db: AsyncSession, reevaluate: bool = False
) -> EvaluationResult:
    """Evaluate a single interaction and store results."""
    # Check if already evaluated
    if not reevaluate:
        existing = await db.execute(
            select(EvaluationResult).where(
                EvaluationResult.interaction_id == interaction.id
            )
        )
        existing_result = existing.scalar_one_or_none()
        if existing_result:
            return existing_result

    engine = get_metrics_engine()
    eval_input = EvalInput(
        query=interaction.query,
        context=interaction.context,
        generated_answer=interaction.generated_answer,
        retrieved_documents=interaction.retrieved_documents,
        ground_truth=interaction.ground_truth,
    )
    scores = engine.evaluate(eval_input)

    if reevaluate:
        existing = await db.execute(
            select(EvaluationResult).where(
                EvaluationResult.interaction_id == interaction.id
            )
        )
        existing_result = existing.scalar_one_or_none()
        if existing_result:
            existing_result.faithfulness = scores.faithfulness
            existing_result.answer_relevance = scores.answer_relevance
            existing_result.context_relevance = scores.context_relevance
            existing_result.answer_correctness = scores.answer_correctness
            existing_result.overall_score = scores.overall_score
            return existing_result

    eval_result = EvaluationResult(
        interaction_id=interaction.id,
        faithfulness=scores.faithfulness,
        answer_relevance=scores.answer_relevance,
        context_relevance=scores.context_relevance,
        answer_correctness=scores.answer_correctness,
        overall_score=scores.overall_score,
    )
    db.add(eval_result)
    await db.flush()
    return eval_result


@router.post("", response_model=EvaluationResponse)
async def evaluate_interaction(
    request: EvaluateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Evaluate a single interaction by ID."""
    result = await db.execute(
        select(RAGInteraction).where(RAGInteraction.id == request.interaction_id)
    )
    interaction = result.scalar_one_or_none()
    if not interaction:
        raise HTTPException(status_code=404, detail="Interaction not found")

    eval_result = await _evaluate_interaction(interaction, db)

    return EvaluationResponse(
        interaction_id=interaction.id,
        scores=EvaluationScores(
            faithfulness=eval_result.faithfulness,
            answer_relevance=eval_result.answer_relevance,
            context_relevance=eval_result.context_relevance,
            answer_correctness=eval_result.answer_correctness,
            overall_score=eval_result.overall_score,
        ),
        evaluated_at=eval_result.evaluated_at,
    )


@router.post("/batch")
async def batch_evaluate(
    request: BatchEvaluateRequest,
    db: AsyncSession = Depends(get_db),
):
    """Evaluate multiple interactions. Supports re-evaluation and filtered batch."""
    stmt = select(RAGInteraction)

    if request.interaction_ids:
        stmt = stmt.where(RAGInteraction.id.in_(request.interaction_ids))
    elif request.filters:
        if "model_name" in request.filters:
            stmt = stmt.where(RAGInteraction.model_name == request.filters["model_name"])
        if "retriever_name" in request.filters:
            stmt = stmt.where(RAGInteraction.retriever_name == request.filters["retriever_name"])

    result = await db.execute(stmt)
    interactions = result.scalars().all()

    evaluated = 0
    errors = []
    for interaction in interactions:
        try:
            await _evaluate_interaction(interaction, db, reevaluate=request.reevaluate)
            evaluated += 1
        except Exception as e:
            errors.append({"interaction_id": str(interaction.id), "error": str(e)})

    return {
        "evaluated": evaluated,
        "errors": errors,
        "total_requested": len(interactions),
    }


@router.post("/queue")
async def queue_evaluation(request: BatchEvaluateRequest):
    """Queue interactions for async evaluation via worker."""
    from backend.workers.evaluation_worker import queue_evaluation_job

    job_id = await queue_evaluation_job(
        interaction_ids=[str(i) for i in request.interaction_ids],
        reevaluate=request.reevaluate,
        filters=request.filters,
    )
    return {"job_id": job_id, "status": "queued"}
