"""OpenAI-style streaming events for a reply the mock already has in full."""

import json
from typing import Iterator


def sse_events(text: str, model: str) -> Iterator[str]:
    """Yield `text` as chat completion chunks, ending with [DONE]."""
    for delta, finish_reason in (({"content": text}, None), ({}, "stop")):
        chunk = {
            "id": "mock-completion-001",
            "object": "chat.completion.chunk",
            "model": model,
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
        }
        yield f"data: {json.dumps(chunk)}\n\n"
    yield "data: [DONE]\n\n"
