"""Logic behind the staff web page, kept separate so it can be tested."""
import hashlib
import hmac
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from . import guardrails
from .agent import ET

LOCK = threading.Lock()
# Planning takes minutes, so it has its own lock and never blocks approvals.
PLAN_LOCK = threading.Lock()


def draft_id(brief):
    """Identifies one drafted brief, so an approval never carries over to a new draft."""
    text = json.dumps([brief["hook"], brief["concept"], brief["script"], brief["shots"]])
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def password_matches(entered, expected):
    return bool(expected) and hmac.compare_digest(str(entered).encode(), str(expected).encode())


def read_json(path, default):
    path = Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def use_allowance(runtime, kind, limit, today=None):
    """Count one use today. Return False when the daily limit is reached."""
    today = str(today or datetime.now(ET).date())
    path = Path(runtime) / "usage.json"
    with LOCK:
        usage = read_json(path, {})
        day = usage.get(today, {})
        if day.get(kind, 0) >= limit:
            return False
        day[kind] = day.get(kind, 0) + 1
        write_json(path, {today: day})
    return True


def allowance_left(runtime, kind, limit, today=None):
    """How many uses of this kind remain today, without counting one."""
    today = str(today or datetime.now(ET).date())
    used = read_json(Path(runtime) / "usage.json", {}).get(today, {}).get(kind, 0)
    return max(0, limit - used)


def data_age_days(result, today=None):
    """Days since the trend data was observed, or None when there is none."""
    stamp = result.get("trend_evidence", {}).get("snapshot_at")
    if not stamp:
        return None
    today = today or datetime.now(ET).date()
    return (today - datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(ET).date()).days


def approve(runtime, result, brief, edits, reviewer):
    """Check the edited brief again, then record the approval for submission to headquarters."""
    if not reviewer.strip():
        raise ValueError("Enter your name.")
    final = {**brief, **edits}
    if len(final["script"]) != 3 or len(final["shots"]) != 3:
        raise ValueError("Keep exactly three script lines and three shots.")
    problems = guardrails.check_copy(final)
    if problems:
        raise ValueError(" ".join(problems))
    record = {"week": result["start"], "format": brief["format"], "approved_by": reviewer.strip()[:80],
              "approved_at": datetime.now(timezone.utc).isoformat(), "drafted_by": result["mode"],
              "draft_id": draft_id(brief), "brief": final}
    path = Path(runtime) / "approvals.json"
    with LOCK:
        records = [item for item in read_json(path, [])
                   if (item["week"], item["format"]) != (record["week"], record["format"])]
        write_json(path, records + [record])
    return record


def approvals_for(runtime, result):
    """Approvals that belong to the briefs currently shown."""
    current = {draft_id(brief) for brief in result["briefs"]}
    return [item for item in read_json(Path(runtime) / "approvals.json", [])
            if item["week"] == result["start"] and item.get("draft_id") in current]


def submission_text(records):
    """The document staff send to headquarters. The app never sends or posts it."""
    lines = ["Video briefs approved by staff for headquarters review", ""]
    for item in records:
        brief = item["brief"]
        lines += [brief["hook"], f"Product: {brief['product']}. Suggested time: {brief['posting_time'][:16]} ET.",
                  brief["concept"], "Script:", *[f"- {line}" for line in brief["script"]],
                  "Shots:", *[f"- {line}" for line in brief["shots"]],
                  f"Approved by {item['approved_by']} on {item['approved_at'][:10]}. "
                  f"Drafting mode: {item['drafted_by']}.", ""]
    return "\n".join(lines)
