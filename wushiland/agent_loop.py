"""A planning agent: the model chooses tools, reads results and submits briefs."""
import json
import time
from datetime import date, timedelta

from . import llm, tools
from .agent import blocked_dates
from .skill import load_skill

# These limits always apply, including when content guardrails are off.
MAX_MODEL_CALLS = 12
MAX_TOOL_CALLS = 30
MAX_SECONDS = 420
MAX_RUN_COST_USD = 2.00


class AgentError(ValueError):
    """The agent could not finish. The caller falls back to templates."""


class AgentPlanner:
    """Fits the planner seam of generate(). Create a new one for each run."""

    def __init__(self, staff_request="", guardrails_enabled=True, recent_ideas=(), recent_drinks=()):
        self.staff_request = str(staff_request).strip()[:600]
        self.guardrails_enabled = guardrails_enabled
        self.recent_ideas = list(recent_ideas)[-20:]
        self.recent_drinks = list(recent_drinks)
        self.messages = []
        self.waiting_submission = None
        self.log = []
        self.model_calls = 0
        self.tool_calls = 0
        self.cost_usd = 0.0
        self.started = None
        self.system = None

    def __call__(self, evidence, feedback, used_formats):
        """Return candidate briefs. A second call passes back rejection reasons."""
        if self.started is None:
            self.started = time.monotonic()
            self.system = llm.INSTRUCTIONS + "\n\n" + load_skill()
            task = {
                "planning_week": evidence["week"],
                "today": evidence["planning_date"],
                "staff_request": self.staff_request or None,
                "already_approved_formats": used_formats,
            }
            if self.recent_ideas:
                task["recent_ideas_do_not_repeat"] = self.recent_ideas
            if "variety" in evidence:
                task["one_drink_from_each_category"] = evidence["variety"]["categories"]
                task["recently_planned_drinks_avoid"] = evidence["variety"]["recent_drinks"]
            self.messages.append({"role": "user", "content": json.dumps(task)})
        else:
            self.messages.append({"role": "user", "content": self.feedback_blocks(feedback, used_formats)})
        return self.run_until_submitted(evidence)

    def feedback_blocks(self, feedback, used_formats):
        text = json.dumps({"rejected": feedback, "already_approved_formats": used_formats,
                           "next_step": "Submit replacements for the rejected briefs only."})
        if self.waiting_submission is None:
            return [{"type": "text", "text": text}]
        # Answer the earlier submit_briefs call, and any other calls made beside it.
        blocks = []
        for call_id, result in self.waiting_submission:
            blocks.append({"type": "tool_result", "tool_use_id": call_id, "content": result or text})
        self.waiting_submission = None
        return blocks

    def check_limits(self):
        if self.model_calls >= MAX_MODEL_CALLS:
            raise AgentError("Agent stopped: model call limit reached.")
        if time.monotonic() - self.started > MAX_SECONDS:
            raise AgentError("Agent stopped: time limit reached.")
        if self.cost_usd >= MAX_RUN_COST_USD:
            raise AgentError("Agent stopped: cost limit for one run reached.")

    def run_until_submitted(self, evidence):
        reminded = False
        while True:
            self.check_limits()
            self.model_calls += 1
            response = llm.send({
                "model": llm.model_name(),
                "max_tokens": llm.MAX_TOKENS,
                "system": self.system,
                "tools": tools.DECLARATIONS,
                "output_config": {"effort": "medium"},
                "cache_control": {"type": "ephemeral"},
                "messages": self.messages,
            })
            self.cost_usd += response["cost_usd"]
            reason = response.get("stop_reason")
            # The reply goes back unchanged, including any thinking blocks.
            self.messages.append({"role": "assistant", "content": response["content"]})
            if reason == "end_turn" and not reminded:
                reminded = True
                self.messages.append({"role": "user", "content": "Submit your briefs with submit_briefs."})
                continue
            if reason != "tool_use":
                raise AgentError(f"Agent stopped without submitting briefs: {reason}.")
            submitted = self.handle_calls(response["content"], evidence)
            if submitted is not None:
                return submitted

    def handle_calls(self, content, evidence):
        """Run every requested tool. Return briefs once they are submitted."""
        results = []
        submitted = None
        for block in content:
            if block.get("type") != "tool_use":
                continue
            self.tool_calls += 1
            if self.tool_calls > MAX_TOOL_CALLS:
                raise AgentError("Agent stopped: tool call limit reached.")
            name = block.get("name")
            arguments = block.get("input") if isinstance(block.get("input"), dict) else {}
            if name == "submit_briefs" and isinstance(arguments.get("briefs"), list):
                submitted = arguments["briefs"]
                self.note(name, arguments, f"{len(submitted)} briefs submitted")
                results.append((block["id"], None))
                continue
            try:
                result = tools.run(name, arguments, evidence, lambda event: posting_dates(evidence, event),
                                   self.guardrails_enabled)
                self.note(name, arguments, summary(result))
                results.append((block["id"], json.dumps(result)))
            except (ValueError, KeyError, TypeError) as error:
                self.note(name, arguments, f"failed: {error}")
                results.append((block["id"], json.dumps({"error": str(error)})))
        if submitted is not None:
            self.waiting_submission = results
            return submitted
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": call_id, "content": result}
            for call_id, result in results
        ]})
        return None

    def note(self, name, arguments, result):
        shown = {key: value for key, value in arguments.items() if key not in ("reason", "briefs")}
        reason = str(arguments.get("reason", ""))[:200]
        self.log.append(f"Agent tool {self.tool_calls}: {name}({json.dumps(shown)[:200]}) "
                        f"because: {reason} Result: {result}")

    def drain_log(self):
        """Hand new trace lines to the caller once."""
        lines, self.log = self.log, []
        return lines


def posting_dates(evidence, event_name):
    start, end = (date.fromisoformat(day) for day in evidence["week"])
    today = date.fromisoformat(evidence["planning_date"])
    blocked = {str(day) for day in blocked_dates(evidence["events"])}
    first = max(start, today)
    last = end
    if event_name is not None:
        event = next((item for item in evidence["events"] if item["name"] == event_name), None)
        if event is None:
            raise ValueError("Unknown event name.")
        if event.get("kind") == "avoid":
            return []
        first = max(first, date.fromisoformat(event["start"]) - timedelta(days=1))
        last = min(end, date.fromisoformat(event["end"]))
    days = [first + timedelta(days=offset) for offset in range((last - first).days + 1)]
    return [str(day) for day in days if str(day) not in blocked]


def summary(result):
    """A short description of a tool result for the staff-facing trace."""
    if "reviews" in result:
        return f"{result['status']}, {len(result['reviews'])} candidates"
    if "references" in result:
        return f"{len(result['references'])} references"
    if "products" in result:
        return f"{len(result['products'])} products"
    if "events" in result:
        return ", ".join(event["name"] for event in result["events"]) or "no listed events"
    return json.dumps(result)[:200]
