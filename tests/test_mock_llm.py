"""The mock must pick replies by word, and stream what the gateway reads."""

import json

import pytest

from mock_llm.responses import FALLBACK, match_response
from mock_llm.sse import sse_events


@pytest.mark.parametrize("message", [
    "Summarize this for me",            # "hi" inside "this"
    "Which shipping option is cheapest", # "hi" inside "which" and "shipping"
    "Is the circuit breaker open",      # "cui" inside "circuit"
    "What is the average storage cost", # "rag" inside "average" and "storage"
    "What happened in his time",        # "hi" plus a suffix is another word
])
def test_keywords_are_not_matched_inside_other_words(message):
    assert match_response(message) == FALLBACK


@pytest.mark.parametrize("message, opening", [
    ("Hi there", "Hello!"),
    ("Greetings", "Hello!"),
    ("What is CMMC Level 2?", "CMMC Level 2 requires"),
    ("Explain AC.L2-3.1.1", "Access Control requirements"),
    ("Which documents were uploaded?", "I found relevant information"),
    ("Review our passwords", "CMMC requires multi-factor"),
])
def test_keywords_match_whole_words_and_their_endings(message, opening):
    assert match_response(message).startswith(opening)


def test_streamed_reply_reassembles_to_the_full_text():
    text = "CMMC Level 2 requires 110 practices.\n\n  Second paragraph."

    lines = "".join(sse_events(text, "mock-model")).splitlines()
    data = [line[len("data: "):] for line in lines if line.startswith("data: ")]

    assert data[-1] == "[DONE]"
    choices = [json.loads(item)["choices"][0] for item in data[:-1]]
    assert "".join(choice["delta"].get("content", "") for choice in choices) == text
    assert choices[-1]["finish_reason"] == "stop"
