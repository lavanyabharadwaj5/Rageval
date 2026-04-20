"""Async evaluation worker using Redis queue."""

import json
import uuid
import asyncio
import logging
from typing import Optional

import redis.asyncio as redis

from backend.shared.config.settings import get_settings
from backend.shared.db.database import get_session
from backend.shared.schemas.models import RAGInteraction, EvaluationResult
from backend.services.evaluation_service.metrics import EvalInput, get_metrics_engine
from backend.services.alerting_service.router import check_alerts

from sqlalchemy import select

logger = logging.getLogger(__name__)
settings = get_settings()

QUEUE_NAME = "rageval:eval_queue"
RESULTS_PREFIX = "rageval:eval_result:"


async def queue_evaluation_job(
    interaction_ids: list[str],
    reevaluate: bool = False,
    filters: Optional[dict] = None,
) -> str:
    """Push an evaluation job to the Redis queue."""
    r = redis.from_url(settings.redis_url, decode_responses=True)
    job_id = str(uuid.uuid4())
    job = {
        "job_id": job_id,
        "interaction_ids": interaction_ids,
        "reevaluate": reevaluate,
        "filters": filters,
    }
    await r.lpush(QUEUE_NAME, json.dumps(job))
    await r.set(f"{RESULTS_PREFIX}{job_id}", json.dumps({"status": "queued"}), ex=3600)
    await r.aclose()
    return job_id


async def process_job(job_data: dict):
    """Process a single evaluation job."""
    job_id = job_data["job_id"]
    r = redis.from_url(settings.redis_url, decode_responses=True)

    try:
        await r.set(f"{RESULTS_PREFIX}{job_id}", json.dumps({"status": "processing"}), ex=3600)

        async with get_session() as db:
            stmt = select(RAGInteraction)

            if job_data.get("interaction_ids"):
                ids = [uuid.UUID(i) for i in job_data["interaction_ids"]]
                stmt = stmt.where(RAGInteraction.id.in_(ids))
            elif job_data.get("filters"):
                filters = job_data["filters"]
                if "model_name" in filters:
                    stmt = stmt.where(RAGInteraction.model_name == filters["model_name"])
                if "retriever_name" in filters:
                    stmt = stmt.where(RAGInteraction.retriever_name == filters["retriever_name"])

            result = await db.execute(stmt)
            interactions = result.scalars().all()

            engine = get_metrics_engine()
            evaluated = 0
            errors = []

            for interaction in interactions:
                try:
                    # Check existing
                    if not job_data.get("reevaluate"):
                        existing = await db.execute(
                            select(EvaluationResult).where(
                                EvaluationResult.interaction_id == interaction.id
                            )
                        )
                        if existing.scalar_one_or_none():
                            continue

                    eval_input = EvalInput(
                        query=interaction.query,
                        context=interaction.context,
                        generated_answer=interaction.generated_answer,
                        retrieved_documents=interaction.retrieved_documents,
                        ground_truth=interaction.ground_truth,
                    )
                    scores = engine.evaluate(eval_input)

                    if job_data.get("reevaluate"):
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
                            evaluated += 1
                            continue

                    eval_result = EvaluationResult(
                        interaction_id=interaction.id,
                        faithfulness=scores.faithfulness,
                        answer_relevance=scores.answer_relevance,
                        context_relevance=scores.context_relevance,
                        answer_correctness=scores.answer_correctness,
                        overall_score=scores.overall_score,
                    )
                    db.add(eval_result)
                    evaluated += 1

                except Exception as e:
                    errors.append({"id": str(interaction.id), "error": str(e)})

            # Check alerts after evaluation
            try:
                await check_alerts(db)
            except Exception as e:
                logger.warning(f"Alert check failed: {e}")

        await r.set(
            f"{RESULTS_PREFIX}{job_id}",
            json.dumps({"status": "completed", "evaluated": evaluated, "errors": errors}),
            ex=3600,
        )

    except Exception as e:
        logger.error(f"Job {job_id} failed: {e}")
        await r.set(
            f"{RESULTS_PREFIX}{job_id}",
            json.dumps({"status": "failed", "error": str(e)}),
            ex=3600,
        )
    finally:
        await r.aclose()


async def worker_loop():
    """Main worker loop - polls Redis queue for jobs."""
    logger.info("Evaluation worker started")
    r = redis.from_url(settings.redis_url, decode_responses=True)

    while True:
        try:
            result = await r.brpop(QUEUE_NAME, timeout=5)
            if result:
                _, job_json = result
                job_data = json.loads(job_json)
                logger.info(f"Processing job {job_data['job_id']}")
                await process_job(job_data)
        except Exception as e:
            logger.error(f"Worker error: {e}")
            await asyncio.sleep(1)


def run_worker():
    """Entry point for the worker process."""
    logging.basicConfig(level=logging.INFO)
    asyncio.run(worker_loop())


if __name__ == "__main__":
    run_worker()
