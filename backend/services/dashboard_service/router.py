"""Dashboard service - aggregation queries and analytics API."""

from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select, and_, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.shared.db.database import get_db
from backend.shared.schemas.api_schemas import (
    AggregatedMetrics,
    ComparisonItem,
    ComparisonResponse,
    FailureItem,
    FailuresResponse,
    EvaluationScores,
    MetricsResponse,
)
from backend.shared.schemas.models import EvaluationResult, RAGInteraction
from backend.shared.utils.cache import get_cached, make_cache_key, set_cached

router = APIRouter(prefix="/metrics", tags=["dashboard"])


def _granularity_trunc(granularity: str):
    """Return SQL date_trunc expression for the given granularity."""
    valid = {"hour", "day", "week", "month"}
    if granularity not in valid:
        granularity = "day"
    return func.date_trunc(granularity, RAGInteraction.created_at)


@router.get("", response_model=MetricsResponse)
async def get_metrics(
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    model_name: Optional[str] = None,
    retriever_name: Optional[str] = None,
    granularity: str = Query(default="day", regex="^(hour|day|week|month)$"),
    db: AsyncSession = Depends(get_db),
):
    """Get aggregated metrics over time."""
    cache_key = make_cache_key(
        "metrics",
        date_from=date_from,
        date_to=date_to,
        model_name=model_name,
        retriever_name=retriever_name,
        granularity=granularity,
    )
    cached = await get_cached(cache_key)
    if cached:
        return MetricsResponse(**cached)

    trunc = _granularity_trunc(granularity)

    stmt = (
        select(
            trunc.label("period"),
            func.avg(EvaluationResult.faithfulness).label("avg_faithfulness"),
            func.avg(EvaluationResult.answer_relevance).label("avg_answer_relevance"),
            func.avg(EvaluationResult.context_relevance).label("avg_context_relevance"),
            func.avg(EvaluationResult.answer_correctness).label("avg_answer_correctness"),
            func.avg(EvaluationResult.overall_score).label("avg_overall_score"),
            func.count(RAGInteraction.id).label("total_queries"),
        )
        .join(EvaluationResult, EvaluationResult.interaction_id == RAGInteraction.id)
        .group_by(trunc)
        .order_by(trunc)
    )

    if date_from:
        stmt = stmt.where(RAGInteraction.created_at >= date_from)
    if date_to:
        stmt = stmt.where(RAGInteraction.created_at <= date_to)
    if model_name:
        stmt = stmt.where(RAGInteraction.model_name == model_name)
    if retriever_name:
        stmt = stmt.where(RAGInteraction.retriever_name == retriever_name)

    result = await db.execute(stmt)
    rows = result.all()

    data = [
        AggregatedMetrics(
            period=str(row.period),
            avg_faithfulness=round(row.avg_faithfulness, 4) if row.avg_faithfulness else None,
            avg_answer_relevance=round(row.avg_answer_relevance, 4) if row.avg_answer_relevance else None,
            avg_context_relevance=round(row.avg_context_relevance, 4) if row.avg_context_relevance else None,
            avg_answer_correctness=round(row.avg_answer_correctness, 4) if row.avg_answer_correctness else None,
            avg_overall_score=round(row.avg_overall_score, 4) if row.avg_overall_score else None,
            total_queries=row.total_queries,
        )
        for row in rows
    ]

    # Summary: overall averages
    summary_stmt = (
        select(
            func.avg(EvaluationResult.faithfulness).label("avg_faithfulness"),
            func.avg(EvaluationResult.answer_relevance).label("avg_answer_relevance"),
            func.avg(EvaluationResult.context_relevance).label("avg_context_relevance"),
            func.avg(EvaluationResult.answer_correctness).label("avg_answer_correctness"),
            func.avg(EvaluationResult.overall_score).label("avg_overall_score"),
            func.count(RAGInteraction.id).label("total"),
        )
        .join(EvaluationResult, EvaluationResult.interaction_id == RAGInteraction.id)
    )
    if date_from:
        summary_stmt = summary_stmt.where(RAGInteraction.created_at >= date_from)
    if date_to:
        summary_stmt = summary_stmt.where(RAGInteraction.created_at <= date_to)
    if model_name:
        summary_stmt = summary_stmt.where(RAGInteraction.model_name == model_name)
    if retriever_name:
        summary_stmt = summary_stmt.where(RAGInteraction.retriever_name == retriever_name)

    summary_row = (await db.execute(summary_stmt)).one()
    summary = {
        "avg_faithfulness": round(summary_row.avg_faithfulness, 4) if summary_row.avg_faithfulness else None,
        "avg_answer_relevance": round(summary_row.avg_answer_relevance, 4) if summary_row.avg_answer_relevance else None,
        "avg_context_relevance": round(summary_row.avg_context_relevance, 4) if summary_row.avg_context_relevance else None,
        "avg_answer_correctness": round(summary_row.avg_answer_correctness, 4) if summary_row.avg_answer_correctness else None,
        "avg_overall_score": round(summary_row.avg_overall_score, 4) if summary_row.avg_overall_score else None,
        "total_queries": summary_row.total,
    }

    response = MetricsResponse(data=data, summary=summary)
    await set_cached(cache_key, response.model_dump())
    return response


@router.get("/failures", response_model=FailuresResponse)
async def get_failures(
    metric: str = Query(default="overall_score"),
    threshold: float = Query(default=0.5),
    limit: int = Query(default=50, le=200),
    offset: int = 0,
    model_name: Optional[str] = None,
    retriever_name: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    """Get low-scoring interactions (failure cases)."""
    metric_col = getattr(EvaluationResult, metric, EvaluationResult.overall_score)

    stmt = (
        select(RAGInteraction, EvaluationResult)
        .join(EvaluationResult, EvaluationResult.interaction_id == RAGInteraction.id)
        .where(metric_col < threshold)
        .order_by(metric_col.asc())
    )

    if model_name:
        stmt = stmt.where(RAGInteraction.model_name == model_name)
    if retriever_name:
        stmt = stmt.where(RAGInteraction.retriever_name == retriever_name)

    # Count total
    count_stmt = (
        select(func.count())
        .select_from(EvaluationResult)
        .join(RAGInteraction, EvaluationResult.interaction_id == RAGInteraction.id)
        .where(metric_col < threshold)
    )
    if model_name:
        count_stmt = count_stmt.where(RAGInteraction.model_name == model_name)
    if retriever_name:
        count_stmt = count_stmt.where(RAGInteraction.retriever_name == retriever_name)
    total = (await db.execute(count_stmt)).scalar() or 0

    stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    rows = result.all()

    failures = [
        FailureItem(
            interaction_id=interaction.id,
            query=interaction.query,
            generated_answer=interaction.generated_answer,
            scores=EvaluationScores(
                faithfulness=eval_result.faithfulness,
                answer_relevance=eval_result.answer_relevance,
                context_relevance=eval_result.context_relevance,
                answer_correctness=eval_result.answer_correctness,
                overall_score=eval_result.overall_score,
            ),
            model_name=interaction.model_name,
            retriever_name=interaction.retriever_name,
            created_at=interaction.created_at,
        )
        for interaction, eval_result in rows
    ]

    return FailuresResponse(failures=failures, total=total)


@router.get("/compare", response_model=ComparisonResponse)
async def compare_models(
    model_names: Optional[str] = Query(default=None, description="Comma-separated model names"),
    retriever_names: Optional[str] = Query(default=None, description="Comma-separated retriever names"),
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    db: AsyncSession = Depends(get_db),
):
    """Compare performance across models and retrievers."""
    stmt = (
        select(
            RAGInteraction.model_name,
            RAGInteraction.retriever_name,
            func.avg(EvaluationResult.faithfulness).label("avg_faithfulness"),
            func.avg(EvaluationResult.answer_relevance).label("avg_answer_relevance"),
            func.avg(EvaluationResult.context_relevance).label("avg_context_relevance"),
            func.avg(EvaluationResult.answer_correctness).label("avg_answer_correctness"),
            func.avg(EvaluationResult.overall_score).label("avg_overall_score"),
            func.count(RAGInteraction.id).label("total_queries"),
            func.avg(RAGInteraction.latency_ms).label("avg_latency_ms"),
        )
        .join(EvaluationResult, EvaluationResult.interaction_id == RAGInteraction.id)
        .group_by(RAGInteraction.model_name, RAGInteraction.retriever_name)
    )

    if model_names:
        names = [n.strip() for n in model_names.split(",")]
        stmt = stmt.where(RAGInteraction.model_name.in_(names))
    if retriever_names:
        names = [n.strip() for n in retriever_names.split(",")]
        stmt = stmt.where(RAGInteraction.retriever_name.in_(names))
    if date_from:
        stmt = stmt.where(RAGInteraction.created_at >= date_from)
    if date_to:
        stmt = stmt.where(RAGInteraction.created_at <= date_to)

    result = await db.execute(stmt)
    rows = result.all()

    comparisons = [
        ComparisonItem(
            model_name=row.model_name,
            retriever_name=row.retriever_name,
            avg_faithfulness=round(row.avg_faithfulness, 4) if row.avg_faithfulness else None,
            avg_answer_relevance=round(row.avg_answer_relevance, 4) if row.avg_answer_relevance else None,
            avg_context_relevance=round(row.avg_context_relevance, 4) if row.avg_context_relevance else None,
            avg_answer_correctness=round(row.avg_answer_correctness, 4) if row.avg_answer_correctness else None,
            avg_overall_score=round(row.avg_overall_score, 4) if row.avg_overall_score else None,
            total_queries=row.total_queries,
            avg_latency_ms=round(row.avg_latency_ms, 1) if row.avg_latency_ms else None,
        )
        for row in rows
    ]

    return ComparisonResponse(comparisons=comparisons)
