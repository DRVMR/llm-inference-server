# ⚡ LLM Inference Server

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Docker](https://img.shields.io/badge/docker-%230db7ed.svg?logo=docker&logoColor=white)](https://www.docker.com/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-009688?logo=fastapi)](https://fastapi.tiangolo.com/)

**OpenAI-compatible** inference server wrapping [Ollama](https://ollama.com/) with production-grade features: API key auth, per-key rate limiting via Redis, streaming support, and full usage tracking in PostgreSQL.

Drop-in replacement for OpenAI API — works with any OpenAI SDK by just changing the `base_url`.

---

## ✨ Features

- 🔌 **OpenAI-compatible API** — `/v1/chat/completions`, `/v1/models`
- 🌊 **Streaming** — SSE token-by-token streaming with `stream: true`
- 🔑 **API key management** — per-key rate limits and model restrictions
- 🚦 **Rate limiting** — Redis sliding window (requests/min per key)
- 📊 **Usage tracking** — full PostgreSQL logs (tokens, latency, errors)
- 🐳 **Docker Compose** — API + PostgreSQL + Redis + Ollama
- 🛡️ **Bearer token auth** — standard `Authorization: Bearer sk-...`

---

## 🚀 Quick Start

```bash
git clone https://github.com/DRVMR/llm-inference-server.git
cd llm-inference-server
cp .env.example .env

# Start all services
docker compose up -d

# Pull a model
docker compose exec ollama ollama pull llama3

# Create an API key
docker compose exec api python scripts/create_api_key.py "my-app" --rpm 30

# Test
curl http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-..." \
  -H "Content-Type: application/json" \
  -d '{
    "model": "llama3",
    "messages": [{"role": "user", "content": "Hello!"}]
  }'
```

---

## 📡 API Reference

### Chat Completions

```bash
POST /v1/chat/completions
Authorization: Bearer sk-your-key

{
  "model": "llama3",
  "messages": [
    {"role": "system", "content": "You are a helpful assistant."},
    {"role": "user", "content": "Explain RAG in 2 sentences."}
  ],
  "temperature": 0.7,
  "stream": false
}
```

### Streaming

```bash
curl -N http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-..." \
  -d '{"model": "llama3", "messages": [...], "stream": true}'
```

### List Models

```bash
GET /v1/models
Authorization: Bearer sk-...
```

### Health

```bash
GET /health   # always 200
GET /ready    # 200 if Ollama is up, 503 otherwise
```

---

## 🏗️ Architecture

```
Client (OpenAI SDK / curl)
         │
         ▼
┌────────────────────────────────────┐
│         FastAPI Application        │
│                                    │
│  AuthMiddleware                    │
│   └─ Validate Bearer token         │
│       (DB lookup + master key)     │
│                                    │
│  RateLimitMiddleware               │
│   └─ Redis sliding window RPM      │
│                                    │
│  Routers:                          │
│   /v1/chat/completions  ──────────►│──► OllamaService
│   /v1/models            ──────────►│──► OllamaService
│   /health /ready        ──────────►│    
└────────────────────────────────────┘
         │
         ▼
  UsageTracker
   └─ PostgreSQL (api_keys, usage_logs)
   
  RateLimiter
   └─ Redis (sliding window per key)
```

---

## ⚙️ Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama URL |
| `DATABASE_URL` | PostgreSQL URL | Async PostgreSQL |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis for rate limiting |
| `MASTER_KEY` | `sk-master-changeme` | Admin key (no rate limit) |
| `DEFAULT_RATE_LIMIT_RPM` | `60` | Default requests/min |

---

## 🔑 API Key Management

```bash
# Create a key
python scripts/create_api_key.py "production" --rpm 100 --tpd 500000

# Restrict to specific models
python scripts/create_api_key.py "limited" --models "llama3,mistral"

# Export usage statistics
python scripts/export_usage_stats.py --format csv
```

---

## 🐍 Python SDK Example

```python
from openai import OpenAI

client = OpenAI(
    api_key="sk-your-key",
    base_url="http://localhost:8000/v1",
)

response = client.chat.completions.create(
    model="llama3",
    messages=[{"role": "user", "content": "What is LangChain?"}],
)
print(response.choices[0].message.content)
```

---

## 📄 License

MIT © 2025 DRVMR
