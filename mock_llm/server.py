"""
Mock LLM Server — Ollama-compatible API for deterministic testing.

This server mimics the Ollama HTTP API so your platform can talk to it
as if it were a real LLM backend. Responses are keyword-matched from
responses.py, making tests fully deterministic with zero GPU cost.

Customize responses.py with your own domain-specific keyword/response pairs.
"""

import time
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from responses import KEYWORD_RESPONSES, FALLBACK
from sse import sse_events

app = FastAPI(title="Mock LLM Server")


def _extract_user_message(body: dict) -> str:
    """Pull the last user-role message from the request."""
    messages = body.get("messages", [])
    for msg in reversed(messages):
        if msg.get("role") == "user":
            return msg.get("content", "")
    return body.get("prompt", "")


def _match_response(text: str) -> str:
    """Match user input against keyword rules, return first match or fallback."""
    lower = text.lower()
    for keywords, response in KEYWORD_RESPONSES:
        if any(kw in lower for kw in keywords):
            return response
    return FALLBACK


@app.get("/")
async def root():
    return {"status": "ok", "mock": True}


@app.get("/api/tags")
async def tags():
    return {
        "models": [
            {
                "name": "mock-model:latest",
                "modified_at": "2026-01-01T00:00:00Z",
                "size": 1_000_000,
            }
        ]
    }


@app.post("/v1/chat/completions")
async def openai_chat(request: Request):
    """OpenAI-compatible chat completions endpoint."""
    body = await request.json()
    user_msg = _extract_user_message(body)
    response_text = _match_response(user_msg)

    if body.get("stream"):
        return StreamingResponse(
            sse_events(response_text, body.get("model", "mock-model")),
            media_type="text/event-stream",
        )

    return JSONResponse({
        "id": "mock-completion-001",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": body.get("model", "mock-model"),
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": response_text},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
    })


@app.post("/api/chat")
async def ollama_chat(request: Request):
    """Ollama-native chat endpoint."""
    body = await request.json()
    user_msg = _extract_user_message(body)
    response_text = _match_response(user_msg)

    return JSONResponse({
        "model": body.get("model", "mock-model"),
        "created_at": "2026-01-01T00:00:00Z",
        "message": {"role": "assistant", "content": response_text},
        "done": True,
    })
