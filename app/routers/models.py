"""Model listing endpoint."""
from __future__ import annotations

import time

from fastapi import APIRouter

from app.schemas.chat import ModelInfo, ModelsListResponse
from app.services.ollama import OllamaService

router = APIRouter()
ollama = OllamaService()


@router.get("/v1/models", response_model=ModelsListResponse)
async def list_models() -> ModelsListResponse:
    """List all available models (OpenAI-compatible)."""
    model_names = await ollama.list_models()
    return ModelsListResponse(
        data=[
            ModelInfo(id=name, created=int(time.time()), owned_by="ollama")
            for name in model_names
        ]
    )
