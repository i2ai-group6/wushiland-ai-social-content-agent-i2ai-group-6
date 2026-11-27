"""A scripted stand-in for the Claude API, so tests run offline."""
import io
import json

USAGE = {"input_tokens": 1000, "output_tokens": 100}


def reply(content, stop_reason, model="claude-sonnet-5-5"):
    return {"model": model, "content": content, "stop_reason": stop_reason, "usage": dict(USAGE)}


def tool_call(call_id, name, **arguments):
    arguments.setdefault("reason", "Needed for this plan.")
    return {"type": "tool_use", "id": call_id, "name": name, "input": arguments}


def brief(format_name, **changes):
    values = {"product": "Black Milk Tea", "event": None, "format": format_name,
              "hook": "A warm tea break", "concept": "Film a handoff at the counter.",
              "why": "Fits the simulated cold week.", "script": ["One", "Two", "Three"],
              "shots": ["Counter", "Cup", "Handoff"], "trend_candidate_id": None,
              "creative_signal_id": None}
    values.update(changes)
    return values


class ScriptedClaude:
    """Returns prepared replies in order and keeps every request body."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append(json.loads(request.data))
        self.headers = dict(request.header_items())
        return io.BytesIO(json.dumps(self.replies.pop(0)).encode())
