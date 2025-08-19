"""OpenAI-compatible /v1/chat/completions endpoint."""
from __future__ import annotations

import json
import time
from typing import AsyncGenerator

import structlog
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse

from app.schemas.chat import (
    ChatCompletionChunk,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatCompletionChoice,
    ChatMessage,
    StreamChoice,
    StreamDelta,
    UsageInfo,
)
from app.services.ollama import OllamaService
from app.services.usage import UsageTracker

logger = structlog.get_logger(__name__)
router = APIRouter()
ollama = OllamaService()
tracker = UsageTracker()


@router.post("/v1/chat/completions")
async def chat_completions(request: Request, body: ChatCompletionRequest):
    """OpenAI-compatible chat completions endpoint."""
    api_key = getattr(request.state, "api_key", None)
    api_key_id = api_key.id if api_key else 0
    api_key_prefix = api_key.key_prefix if api_key else "master"
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent", "")[:256]

    # Check model is available
    if api_key and api_key.allowed_models:
        import json as _json
        allowed = _json.loads(api_key.allowed_models)
        if body.model not in allowed:
            return JSONResponse(
                status_code=403,
                content={"error": {"message": f"Model {body.model} not allowed for this key", "type": "permission_error"}},
            )

    if body.stream:
        return StreamingResponse(
            _stream_response(
                body, api_key_id, api_key_prefix, client_ip, user_agent
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    # Non-streaming
    start_time = time.monotonic()
    try:
        content, prompt_tokens, completion_tokens = await ollama.chat_completion(
            model=body.model,
            messages=body.messages,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            top_p=body.top_p,
            stop=body.stop if isinstance(body.stop, list) else ([body.stop] if body.stop else None),
        )
        elapsed_ms = int((time.monotonic() - start_time) * 1000)

        response = ChatCompletionResponse(
            model=body.model,
            choices=[
                ChatCompletionChoice(
                    index=0,
                    message=ChatMessage(role="assistant", content=content),
                    finish_reason="stop",
                )
            ],
            usage=UsageInfo(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
            ),
        )

        # Log usage asynchronously
        await tracker.record(
            api_key_id=api_key_id,
            api_key_prefix=api_key_prefix,
            model=body.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            response_time_ms=elapsed_ms,
            streaming=False,
            ip_address=client_ip,
            user_agent=user_agent,
        )

        logger.info(
            "Chat completion",
            model=body.model,
            tokens=prompt_tokens + completion_tokens,
            elapsed_ms=elapsed_ms,
        )
        return response

    except Exception as e:
        elapsed_ms = int((time.monotonic() - start_time) * 1000)
        logger.error("Chat completion failed", error=str(e), model=body.model)
        await tracker.record(
            api_key_id=api_key_id,
            api_key_prefix=api_key_prefix,
            model=body.model,
            prompt_tokens=0,
            completion_tokens=0,
            response_time_ms=elapsed_ms,
            error=str(e)[:500],
        )
        return JSONResponse(
            status_code=500,
            content={"error": {"message": str(e), "type": "server_error"}},
        )


async def _stream_response(
    body: ChatCompletionRequest,
    api_key_id: int,
    api_key_prefix: str,
    client_ip: str | None,
    user_agent: str,
) -> AsyncGenerator[str, None]:
    """Generate SSE stream for chat completion."""
    start_time = time.monotonic()
    completion_id = f"chatcmpl-stream-{int(time.time())}"
    prompt_tokens = 0
    completion_tokens = 0

    # First chunk with role
    first_chunk = ChatCompletionChunk(
        id=completion_id,
        model=body.model,
        choices=[StreamChoice(index=0, delta=StreamDelta(role="assistant"))],
    )
    yield f"data: {first_chunk.model_dump_json()}\n\n"

    try:
        async for token, done, usage in ollama.chat_stream(
            model=body.model,
            messages=body.messages,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
            top_p=body.top_p,
        ):
            if usage:
                prompt_tokens = usage.get("prompt_tokens", 0)
                completion_tokens = usage.get("completion_tokens", 0)

            if token:
                chunk = ChatCompletionChunk(
                    id=completion_id,
                    model=body.model,
                    choices=[StreamChoice(index=0, delta=StreamDelta(content=token))],
                )
                yield f"data: {chunk.model_dump_json()}\n\n"

            if done:
                final_chunk = ChatCompletionChunk(
                    id=completion_id,
                    model=body.model,
                    choices=[StreamChoice(index=0, delta=StreamDelta(), finish_reason="stop")],
                )
                yield f"data: {final_chunk.model_dump_json()}\n\n"
                yield "data: [DONE]\n\n"
                break

    except Exception as e:
        logger.error("Stream failed", error=str(e))
        yield f"data: {json.dumps({'error': {'message': str(e), 'type': 'server_error'}})}\n\n"
    finally:
        elapsed_ms = int((time.monotonic() - start_time) * 1000)
        await tracker.record(
            api_key_id=api_key_id,
            api_key_prefix=api_key_prefix,
            model=body.model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            response_time_ms=elapsed_ms,
            streaming=True,
            ip_address=client_ip,
            user_agent=user_agent,
        )
