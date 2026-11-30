"""Evaluate the planner: generate briefs, run automatic checks and collect ratings.

Generate and check:  python scripts/evaluate.py generate            (uses the model if a key is set)
Summarise ratings:   python scripts/evaluate.py ratings FILE.csv
"""
import argparse
import csv
import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from wushiland import budget, guardrails  # noqa: E402
from wushiland.agent import ET, blocked_dates, generate  # noqa: E402
from wushiland.agent_loop import AgentPlanner  # noqa: E402
from wushiland.critic import score_briefs  # noqa: E402
from wushiland.language import translate  # noqa: E402
from wushiland.llm import review_trends  # noqa: E402
from wushiland.snapshot import saved_data  # noqa: E402
from wushiland.weekly import week_start  # noqa: E402

SCORES = ("client_score_usefulness", "client_score_brand", "team_score_usefulness", "team_score_brand")
COLUMNS = ("id", "week", "drafting_mode", "product", "posting_time", "hook", "concept", "script", "shots",
           "sources", *SCORES, "notes")
TARGET = 3.0


def safe_cell(value):
    """Stop spreadsheet programs from running a cell as a formula."""
    text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text


def check_week(result):
    """Automatic checks for one generated week."""
    briefs = result["briefs"]
    blocked = {str(day) for day in blocked_dates(result["events"])}
    return {"week": result["start"], "mode": result["mode"], "briefs": len(briefs),
            "count_3_to_5": 3 <= len(briefs) <= 5,
            "on_blocked_day": sum(b["posting_time"][:10] in blocked for b in briefs),
            "without_source_or_reason": sum(not b["sources"] or not b["rationale"] for b in briefs),
            "failing_content_rules": sum(bool(guardrails.check_copy(b)) for b in briefs),
            "citing_a_trend": sum(bool(b.get("trend_candidate_id")) for b in briefs)}


def run_generate(args):
    today = datetime.now(ET).date()
    has_key = bool(os.getenv("ANTHROPIC_API_KEY", "").strip()) and not args.templates
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows, checks, drinks = [], [], []
    before = budget.spent_this_month()
    planned = []
    for offset in range(args.weeks):
        start = week_start(today, offset + 1)
        with saved_data():
            planner = AgentPlanner(recent_ideas=planned, recent_drinks=drinks[-10:]) if has_key else None
            result = generate(start, as_of=today, planner=planner,
                              reviewer=review_trends if has_key else None,
                              critic=score_briefs if has_key else None,
                              translator=translate if has_key else None)
        planned += [f"{b['hook']} | {b['concept'][:120]}" for b in result["briefs"]]
        drinks += [b["product"] for b in result["briefs"]]
        (out / f"week-{start}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        checks.append(check_week(result))
        for brief in result["briefs"]:
            row = {"id": f"B{len(rows) + 1:02d}", "week": str(start), "drafting_mode": result["mode"],
                   "product": brief["product"], "posting_time": brief["posting_time"][:16], "hook": brief["hook"],
                   "concept": brief["concept"], "script": " | ".join(brief["script"]),
                   "shots": " | ".join(brief["shots"]), "sources": " ".join(brief["sources"])}
            rows.append({key: safe_cell(row.get(key, "")) for key in COLUMNS})
        print(checks[-1], flush=True)
    with (out / "ratings.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    summary = {"generated_on": str(today), "briefs": len(rows), "weeks": checks,
               "model_cost_usd": round(budget.spent_this_month() - before, 4),
               "passed": all(c["count_3_to_5"] and not c["on_blocked_day"] and not c["without_source_or_reason"]
                             and not c["failing_content_rules"] for c in checks)}
    (out / "checks.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"{len(rows)} briefs. Automatic checks {'passed' if summary['passed'] else 'FAILED'}. "
          f"Model cost about ${summary['model_cost_usd']}. Rate them in {out / 'ratings.csv'} (1 to 5).")
    return 0


def summarise(rows):
    """Average each score column, ignoring blank cells."""
    report = {}
    for column in SCORES:
        values = [float(row[column]) for row in rows if str(row.get(column, "")).strip()]
        if any(not 1 <= value <= 5 for value in values):
            raise ValueError(f"{column}: scores must be between 1 and 5.")
        report[column] = {"rated": len(values), "of": len(rows),
                          "average": round(sum(values) / len(values), 2) if values else None,
                          "meets_target": bool(values) and sum(values) / len(values) >= TARGET}
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("generate")
    make.add_argument("--weeks", type=int, default=4)
    make.add_argument("--templates", action="store_true", help="No model calls")
    make.add_argument("--out", default=str(ROOT / "runtime" / "evaluation"))
    rated = commands.add_parser("ratings")
    rated.add_argument("file")
    args = parser.parse_args(argv)
    if args.command == "generate":
        return run_generate(args)
    with open(args.file, newline="", encoding="utf-8-sig") as handle:
        print(json.dumps(summarise(list(csv.DictReader(handle))), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
