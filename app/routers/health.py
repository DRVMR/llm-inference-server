"""Health check endpoints."""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.services.ollama import OllamaService

router = APIRouter()
ollama = OllamaService()


@router.get("/health")
async def health() -> dict:
    """Basic health check."""
    return {"status": "ok"}


@router.get("/ready")
async def ready() -> JSONResponse:
    """Readiness check — verifies Ollama is reachable."""
    ollama_ok = await ollama.health_check()
    status = "ready" if ollama_ok else "not_ready"
    code = 200 if ollama_ok else 503
    return JSONResponse(
        status_code=code,
        content={
            "status": status,
            "ollama": "up" if ollama_ok else "down",
        },
    )
