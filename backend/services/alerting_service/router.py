"""Alerting service - metric threshold alerts and notifications."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from backend.shared.db.database import get_db
from backend.shared.schemas.api_schemas import (
    AlertRuleCreate,
    AlertRuleResponse,
    AlertEventResponse,
)
from backend.shared.schemas.models import AlertRule, AlertEvent, EvaluationResult, RAGInteraction

router = APIRouter(prefix="/alerts", tags=["alerting"])


@router.post("/rules", response_model=AlertRuleResponse)
async def create_alert_rule(
    request: AlertRuleCreate,
    db: AsyncSession = Depends(get_db),
):
    """Create a new alert rule."""
    valid_metrics = {
        "faithfulness", "answer_relevance", "context_relevance",
        "answer_correctness", "overall_score",
    }
    if request.metric not in valid_metrics:
        raise HTTPException(status_code=400, detail=f"Invalid metric. Must be one of: {valid_metrics}")

    rule = AlertRule(
        name=request.name,
        metric=request.metric,
        operator=request.operator,
        threshold=request.threshold,
        window_minutes=request.window_minutes,
        model_name=request.model_name,
        retriever_name=request.retriever_name,
        cooldown_minutes=request.cooldown_minutes,
    )
    db.add(rule)
    await db.flush()
    return AlertRuleResponse(
        id=rule.id,
        name=rule.name,
        metric=rule.metric,
        operator=rule.operator,
        threshold=rule.threshold,
        window_minutes=rule.window_minutes,
        enabled=rule.enabled,
        created_at=rule.created_at,
    )


@router.get("/rules", response_model=list[AlertRuleResponse])
async def list_alert_rules(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AlertRule).order_by(AlertRule.created_at.desc()))
    rules = result.scalars().all()
    return [
        AlertRuleResponse(
            id=r.id, name=r.name, metric=r.metric, operator=r.operator,
            threshold=r.threshold, window_minutes=r.window_minutes,
            enabled=r.enabled, created_at=r.created_at,
        )
        for r in rules
    ]


@router.delete("/rules/{rule_id}")
async def delete_alert_rule(rule_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AlertRule).where(AlertRule.id == rule_id))
    rule = result.scalar_one_or_none()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    await db.delete(rule)
    return {"message": "Rule deleted"}


@router.patch("/rules/{rule_id}/toggle")
async def toggle_alert_rule(rule_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AlertRule).where(AlertRule.id == rule_id))
    rule = result.scalar_one_or_none()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    rule.enabled = not rule.enabled
    return {"enabled": rule.enabled}


@router.get("/events", response_model=list[AlertEventResponse])
async def list_alert_events(
    limit: int = Query(default=50, le=200),
    acknowledged: Optional[bool] = None,
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(AlertEvent, AlertRule.name)
        .join(AlertRule, AlertEvent.rule_id == AlertRule.id)
        .order_by(AlertEvent.triggered_at.desc())
    )
    if acknowledged is not None:
        stmt = stmt.where(AlertEvent.acknowledged == acknowledged)
    stmt = stmt.limit(limit)

    result = await db.execute(stmt)
    rows = result.all()
    return [
        AlertEventResponse(
            id=event.id,
            rule_id=event.rule_id,
            rule_name=rule_name,
            metric_value=event.metric_value,
            message=event.message,
            acknowledged=event.acknowledged,
            triggered_at=event.triggered_at,
        )
        for event, rule_name in rows
    ]


@router.patch("/events/{event_id}/acknowledge")
async def acknowledge_alert(event_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(AlertEvent).where(AlertEvent.id == event_id))
    event = result.scalar_one_or_none()
    if not event:
        raise HTTPException(status_code=404, detail="Alert event not found")
    event.acknowledged = True
    return {"acknowledged": True}


# ─── Alert checking logic ───


OPERATORS = {
    "lt": lambda val, threshold: val < threshold,
    "gt": lambda val, threshold: val > threshold,
    "lte": lambda val, threshold: val <= threshold,
    "gte": lambda val, threshold: val >= threshold,
}


async def check_alerts(db: AsyncSession) -> list[dict]:
    """Check all enabled alert rules and fire alerts as needed."""
    result = await db.execute(select(AlertRule).where(AlertRule.enabled == True))
    rules = result.scalars().all()
    fired = []

    for rule in rules:
        # Check cooldown
        cooldown_cutoff = datetime.now(timezone.utc) - timedelta(minutes=rule.cooldown_minutes)
        recent_alert = await db.execute(
            select(AlertEvent)
            .where(AlertEvent.rule_id == rule.id)
            .where(AlertEvent.triggered_at > cooldown_cutoff)
            .limit(1)
        )
        if recent_alert.scalar_one_or_none():
            continue

        # Compute metric average in window
        window_start = datetime.now(timezone.utc) - timedelta(minutes=rule.window_minutes)
        metric_col = getattr(EvaluationResult, rule.metric, None)
        if metric_col is None:
            continue

        stmt = (
            select(func.avg(metric_col))
            .join(RAGInteraction, EvaluationResult.interaction_id == RAGInteraction.id)
            .where(EvaluationResult.evaluated_at >= window_start)
            .where(metric_col.isnot(None))
        )
        if rule.model_name:
            stmt = stmt.where(RAGInteraction.model_name == rule.model_name)
        if rule.retriever_name:
            stmt = stmt.where(RAGInteraction.retriever_name == rule.retriever_name)

        avg_value = (await db.execute(stmt)).scalar()
        if avg_value is None:
            continue

        op_fn = OPERATORS.get(rule.operator)
        if op_fn and op_fn(avg_value, rule.threshold):
            message = (
                f"Alert '{rule.name}': {rule.metric} avg={avg_value:.4f} "
                f"{rule.operator} {rule.threshold} in last {rule.window_minutes}min"
            )
            event = AlertEvent(
                rule_id=rule.id,
                metric_value=round(avg_value, 4),
                message=message,
            )
            db.add(event)
            fired.append({"rule": rule.name, "message": message, "value": round(avg_value, 4)})

    if fired:
        await db.flush()

    return fired
