"""Ollama API client with streaming support."""
from __future__ import annotations

import json
from typing import AsyncGenerator, Dict, List, Optional, Tuple

import httpx
import structlog

from app.config import settings
from app.schemas.chat import ChatMessage

logger = structlog.get_logger(__name__)


class OllamaService:
    """Async client for Ollama with streaming and usage tracking."""

    def __init__(
        self,
        base_url: str = settings.ollama_base_url,
        timeout: float = settings.ollama_timeout,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _build_payload(
        self,
        model: str,
        messages: List[ChatMessage],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        top_p: float = 1.0,
        stream: bool = False,
        stop: Optional[List[str]] = None,
    ) -> dict:
        payload: dict = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "stream": stream,
            "options": {
                "temperature": temperature,
                "top_p": top_p,
            },
        }
        if max_tokens:
            payload["options"]["num_predict"] = max_tokens
        if stop:
            payload["options"]["stop"] = stop if isinstance(stop, list) else [stop]
        return payload

    def _estimate_tokens(self, text: str) -> int:
        """Rough token count estimate (1 token ≈ 4 chars)."""
        return max(1, len(text) // 4)

    async def chat_completion(
        self,
        model: str,
        messages: List[ChatMessage],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        top_p: float = 1.0,
        stop: Optional[List[str]] = None,
    ) -> Tuple[str, int, int]:
        """Generate a complete (non-streaming) response.

        Returns (response_text, prompt_tokens, completion_tokens).
        """
        payload = self._build_payload(model, messages, temperature, max_tokens, top_p, False, stop)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(f"{self.base_url}/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()

        content = data.get("message", {}).get("content", "")
        prompt_tokens = data.get("prompt_eval_count", self._estimate_tokens(
            " ".join(m.content for m in messages)
        ))
        completion_tokens = data.get("eval_count", self._estimate_tokens(content))

        logger.debug(
            "Chat completion done",
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        return content, prompt_tokens, completion_tokens

    async def chat_stream(
        self,
        model: str,
        messages: List[ChatMessage],
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        top_p: float = 1.0,
    ) -> AsyncGenerator[Tuple[str, bool, Optional[dict]], None]:
        """Stream response tokens from Ollama.

        Yields (token, is_done, usage_stats).
        usage_stats is populated on the final chunk.
        """
        payload = self._build_payload(model, messages, temperature, max_tokens, top_p, True)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            async with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    try:
                        data = json.loads(line)
                        token = data.get("message", {}).get("content", "")
                        done = data.get("done", False)
                        usage = None
                        if done:
                            usage = {
                                "prompt_tokens": data.get("prompt_eval_count", 0),
                                "completion_tokens": data.get("eval_count", 0),
                            }
                        yield token, done, usage
                        if done:
                            break
                    except json.JSONDecodeError:
                        continue

    async def list_models(self) -> List[str]:
        """List all available Ollama models."""
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{self.base_url}/api/tags")
            resp.raise_for_status()
            return [m["name"] for m in resp.json().get("models", [])]

    async def health_check(self) -> bool:
        """Check if Ollama is reachable."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                return resp.status_code == 200
        except Exception:
            return False
