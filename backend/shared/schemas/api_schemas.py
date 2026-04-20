"""Pydantic schemas for API request/response validation."""

import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ─── Logging Schemas ───


class DocumentChunk(BaseModel):
    content: str
    source: str = ""
    score: float = 0.0
    metadata: dict = Field(default_factory=dict)


class LogInteractionRequest(BaseModel):
    query: str
    retrieved_documents: list[DocumentChunk]
    context: str
    generated_answer: str
    ground_truth: Optional[str] = None
    model_name: str
    retriever_name: str
    latency_ms: int = Field(ge=0)
    metadata: Optional[dict] = None


class LogInteractionResponse(BaseModel):
    id: uuid.UUID
    created_at: datetime
    message: str = "Interaction logged successfully"


# ─── Evaluation Schemas ───


class EvaluateRequest(BaseModel):
    interaction_id: uuid.UUID


class BatchEvaluateRequest(BaseModel):
    interaction_ids: list[uuid.UUID] = Field(default_factory=list)
    reevaluate: bool = False
    filters: Optional[dict] = None  # e.g., {"model_name": "qwen", "date_from": "..."}


class EvaluationScores(BaseModel):
    faithfulness: Optional[float] = None
    answer_relevance: Optional[float] = None
    context_relevance: Optional[float] = None
    answer_correctness: Optional[float] = None
    overall_score: Optional[float] = None


class EvaluationResponse(BaseModel):
    interaction_id: uuid.UUID
    scores: EvaluationScores
    evaluated_at: datetime


# ─── Metrics / Dashboard Schemas ───


class MetricsQuery(BaseModel):
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    model_name: Optional[str] = None
    retriever_name: Optional[str] = None
    granularity: str = "day"  # hour, day, week


class AggregatedMetrics(BaseModel):
    period: str
    avg_faithfulness: Optional[float] = None
    avg_answer_relevance: Optional[float] = None
    avg_context_relevance: Optional[float] = None
    avg_answer_correctness: Optional[float] = None
    avg_overall_score: Optional[float] = None
    total_queries: int = 0


class MetricsResponse(BaseModel):
    data: list[AggregatedMetrics]
    summary: dict = Field(default_factory=dict)


# ─── Failure Schemas ───


class FailureQuery(BaseModel):
    metric: str = "overall_score"
    threshold: float = 0.5
    limit: int = 50
    offset: int = 0
    model_name: Optional[str] = None
    retriever_name: Optional[str] = None


class FailureItem(BaseModel):
    interaction_id: uuid.UUID
    query: str
    generated_answer: str
    scores: EvaluationScores
    model_name: str
    retriever_name: str
    created_at: datetime


class FailuresResponse(BaseModel):
    failures: list[FailureItem]
    total: int


# ─── Comparison Schemas ───


class ComparisonQuery(BaseModel):
    model_names: list[str] = Field(default_factory=list)
    retriever_names: list[str] = Field(default_factory=list)
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None


class ComparisonItem(BaseModel):
    model_name: str
    retriever_name: str
    avg_faithfulness: Optional[float] = None
    avg_answer_relevance: Optional[float] = None
    avg_context_relevance: Optional[float] = None
    avg_answer_correctness: Optional[float] = None
    avg_overall_score: Optional[float] = None
    total_queries: int = 0
    avg_latency_ms: Optional[float] = None


class ComparisonResponse(BaseModel):
    comparisons: list[ComparisonItem]


# ─── Alert Schemas ───


class AlertRuleCreate(BaseModel):
    name: str
    metric: str  # faithfulness, answer_relevance, context_relevance, answer_correctness, overall_score
    operator: str = "lt"  # lt, gt, lte, gte
    threshold: float
    window_minutes: int = 60
    model_name: Optional[str] = None
    retriever_name: Optional[str] = None
    cooldown_minutes: int = 30


class AlertRuleResponse(BaseModel):
    id: uuid.UUID
    name: str
    metric: str
    operator: str
    threshold: float
    window_minutes: int
    enabled: bool
    created_at: datetime


class AlertEventResponse(BaseModel):
    id: uuid.UUID
    rule_id: uuid.UUID
    rule_name: str = ""
    metric_value: float
    message: str
    acknowledged: bool
    triggered_at: datetime


# ─── Interaction Detail ───


class InteractionDetail(BaseModel):
    id: uuid.UUID
    query: str
    retrieved_documents: list[DocumentChunk]
    context: str
    generated_answer: str
    ground_truth: Optional[str] = None
    model_name: str
    retriever_name: str
    latency_ms: int
    metadata: Optional[dict] = None
    created_at: datetime
    scores: Optional[EvaluationScores] = None
    evaluated_at: Optional[datetime] = None
