"""Code demo: watch the agent choose tools, read results and revise rejected drafts.

Live (paid, about $0.20):  python scripts/demo_agent.py
Saved run (free, offline): python scripts/demo_agent.py --replay

The loop shown here is in wushiland/agent_loop.py. This script saves nothing.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from wushiland.agent import ET, generate  # noqa: E402
from wushiland.agent_loop import AgentPlanner  # noqa: E402
from wushiland.chat import latest_result, recent_drinks, recent_ideas  # noqa: E402
from wushiland.critic import score_briefs  # noqa: E402
from wushiland.snapshot import saved_data  # noqa: E402
from wushiland.weekly import week_start  # noqa: E402


class ShownPlanner(AgentPlanner):
    """The real agent, printing each tool call as it happens."""

    def note(self, name, arguments, result):
        super().note(name, arguments, result)
        print(self.log[-1] + "\n", flush=True)

    def __call__(self, evidence, feedback, used_formats):
        if feedback:
            print("Code and the brand score sent drafts back:")
            print("\n".join(f"  {reason}" for reason in feedback) + "\n", flush=True)
        return super().__call__(evidence, feedback, used_formats)


def final_rejections(trace):
    """Drafts still rejected after the last round. The agent gets no further revision for these."""
    rounds = [index for index, line in enumerate(trace) if line.startswith("Model round ")]
    if not rounds:
        return []
    count = int(re.search(r"(\d+) rejected", trace[rounds[-1]])[1])
    return trace[rounds[-1] + 1:][:count]


def show_plan(result):
    print(f"Plan for {result['start']} to {result['end']} ({result['mode']}):")
    for number, brief in enumerate(result["briefs"], 1):
        print(f"  {number}. {brief['posting_time'][:10]}  {brief['product']}: {brief['hook']}")


def replay(path):
    result = json.loads(Path(path).read_text(encoding="utf-8")) if path else latest_result()
    if not result:
        print("No saved report was found.", file=sys.stderr)
        return 1
    print(f"SAVED RUN from {result['as_of']}. No model is called.\n")
    print("\n\n".join(result["trace"]) + "\n")
    show_plan(result)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--replay", nargs="?", const="", metavar="REPORT.json",
                        help="Show a saved run, by default the current shared report")
    parser.add_argument("--request", default="", help="A staff request for the agent")
    args = parser.parse_args(argv)
    if args.replay is not None:
        return replay(args.replay)
    if not os.getenv("ANTHROPIC_API_KEY", "").strip():
        print("ANTHROPIC_API_KEY is missing. Use --replay to show a saved run.", file=sys.stderr)
        return 1
    today = datetime.now(ET).date()
    start = week_start(today, 1)
    print(f"Goal: up to five video briefs for the week of {start}. The model decides which tools to call.\n",
          flush=True)
    with saved_data():
        planner = ShownPlanner(args.request, recent_ideas=recent_ideas(start), recent_drinks=recent_drinks(start))
        result = generate(start, as_of=today, planner=planner, critic=score_briefs)
    if result["mode"] == "Templates":
        print("TEMPLATE FALLBACK. The agent did not produce these briefs.")
        print("\n".join(result["trace"]))
    left_out = final_rejections(result["trace"])
    if left_out:
        print("Still rejected after the last round, so left out:")
        print("\n".join(f"  {reason}" for reason in left_out) + "\n")
    show_plan(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
