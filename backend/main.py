"""FastAPI application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.shared.config.settings import get_settings
from backend.shared.db.database import engine, Base
from backend.services.logging_service.router import router as logging_router
from backend.services.evaluation_service.router import router as evaluation_router
from backend.services.dashboard_service.router import router as dashboard_router
from backend.services.alerting_service.router import router as alerting_router, check_alerts
from backend.services.milvus_service.router import router as milvus_router
from backend.shared.db.database import get_session

logger = logging.getLogger(__name__)
settings = get_settings()


async def periodic_alert_check():
    """Background task to periodically check alert rules."""
    while True:
        try:
            async with get_session() as db:
                fired = await check_alerts(db)
                for alert in fired:
                    logger.warning(f"ALERT FIRED: {alert['message']}")
        except Exception as e:
            logger.error(f"Alert check error: {e}")
        await asyncio.sleep(settings.alert_check_interval_seconds)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting RAG Eval Dashboard")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("Database tables created")

    # Start background alert checker
    alert_task = asyncio.create_task(periodic_alert_check())

    yield

    # Shutdown
    alert_task.cancel()
    await engine.dispose()
    logger.info("Shutdown complete")


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# API Key authentication middleware (only active if RAGEVAL_API_KEY is set)
@app.middleware("http")
async def api_key_auth(request: Request, call_next):
    # Skip auth for health check and docs
    if request.url.path in ("/health", "/docs", "/redoc", "/openapi.json"):
        return await call_next(request)

    if settings.api_key:
        key = request.headers.get(settings.api_key_header)
        if key != settings.api_key:
            return JSONResponse(status_code=401, content={"detail": "Invalid or missing API key"})

    return await call_next(request)


# Mount routers
prefix = settings.api_prefix
app.include_router(logging_router, prefix=prefix)
app.include_router(evaluation_router, prefix=prefix)
app.include_router(dashboard_router, prefix=prefix)
app.include_router(alerting_router, prefix=prefix)
app.include_router(milvus_router, prefix=prefix)


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": settings.app_name}


@app.get(f"{prefix}/models")
async def list_models():
    """Get available models and retrievers from logged data."""
    from sqlalchemy import select, func
    from backend.shared.schemas.models import RAGInteraction

    async with get_session() as db:
        models = await db.execute(select(RAGInteraction.model_name).distinct())
        retrievers = await db.execute(select(RAGInteraction.retriever_name).distinct())
        return {
            "models": [m[0] for m in models.all()],
            "retrievers": [r[0] for r in retrievers.all()],
        }
