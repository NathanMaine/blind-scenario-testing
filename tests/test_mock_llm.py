"""The mock's streaming events must be what the gateway reads."""

import json

from mock_llm.sse import sse_events


def test_streamed_reply_reassembles_to_the_full_text():
    text = "CMMC Level 2 requires 110 practices.\n\n  Second paragraph."

    lines = "".join(sse_events(text, "mock-model")).splitlines()
    data = [line[len("data: "):] for line in lines if line.startswith("data: ")]

    assert data[-1] == "[DONE]"
    choices = [json.loads(item)["choices"][0] for item in data[:-1]]
    assert "".join(choice["delta"].get("content", "") for choice in choices) == text
    assert choices[-1]["finish_reason"] == "stop"
