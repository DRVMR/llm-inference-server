"""FastAPI application factory."""
from __future__ import annotations

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import engine
from app.db.models import Base
from app.middleware.auth import AuthMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.routers import chat, health, models

logger = structlog.get_logger(__name__)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="LLM Inference Server",
        description="OpenAI-compatible API for local LLMs via Ollama",
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Custom middlewares (order matters — last added runs first)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(AuthMiddleware)

    # Routers
    app.include_router(health.router, tags=["Health"])
    app.include_router(models.router, tags=["Models"])
    app.include_router(chat.router, tags=["Chat"])

    @app.on_event("startup")
    async def startup():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("LLM Inference Server started", host=settings.host, port=settings.port)

    @app.on_event("shutdown")
    async def shutdown():
        await engine.dispose()
        logger.info("Server stopped")

    return app


app = create_app()
