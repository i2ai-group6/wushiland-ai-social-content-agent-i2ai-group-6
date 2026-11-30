"""The automatic Monday report: plan the week, save it and notify staff.

Run with: python -m wushiland.weekly
It never posts to social media. It starts a paid data collection only with --collect.
"""
import argparse
import json
import os
import re
import smtplib
import ssl
import sys
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from . import budget
from .agent import ET, generate
from .agent_loop import AgentPlanner
from .chat import recent_drinks, recent_ideas
from .critic import score_briefs
from .email_report import weekly_email
from .ingest.apify import ApifyError, collect
from .language import label, translate
from .llm import review_trends
from .snapshot import saved_data

ROOT = Path(__file__).resolve().parent.parent
WEBHOOK_HOSTS = {"hooks.slack.com", "discord.com"}
EMAIL = re.compile(r"[^@\s,<>]+@[^@\s,<>]+\.[^@\s,<>]+")


def week_start(today, weeks_ahead=0):
    """The Monday of this week, or of a later week."""
    return today - timedelta(days=today.weekday()) + timedelta(weeks=weeks_ahead)


def build_report(result, spent, cap, notes=()):
    """Turn a result into a plain text report for staff."""
    lines = [f"# Weekly video briefs: {result['start']} to {result['end']}", ""]
    if result["mode"] == "Templates":
        lines += ["**TEMPLATE FALLBACK. The AI agent did not produce these briefs.**", ""]
    elif result["mode"] == "Mixed":
        lines += ["**Some briefs below are templates, not AI drafts.**", ""]
    weather = result["weather"]
    for note in notes:
        lines += [f"**Data warning:** {note}", ""]
    snapshot = result.get("trend_evidence", {}).get("snapshot_at") or "none"
    lines += [
        "Drafts for staff review. Nothing has been posted.",
        "",
        f"- Drafting mode: {result['mode']}",
        f"- Weather ({weather.get('label', 'SIMULATED')}): {weather['condition']}, {weather['fahrenheit']}F",
        f"- Trend data last updated: {snapshot}",
        f"- Model spend this month (estimate): ${spent:.4f} of ${cap:.2f}",
        "",
    ]
    if not result["briefs"]:
        lines += ["No eligible posting date remains in this week.", ""]
    for number, brief in enumerate(result["briefs"], 1):
        posting = datetime.fromisoformat(brief["posting_time"]).strftime("%a %b %d, %I:%M %p ET")
        lines += [f"## {number}. {brief['hook']}", "",
                  f"Product: {brief['product']}. Suggested post: {posting}.", "",
                  brief["concept"], "", "Script:"]
        lines += [f"- {line}" for line in brief["script"]]
        lines += ["", "Shots:"]
        lines += [f"- {line}" for line in brief["shots"]]
        lines += ["", "Why:"]
        lines += [f"- {line}" for line in brief["rationale"]]
        lines += ["", "Sources:"]
        lines += [f"- {source}" for source in dict.fromkeys(brief["sources"])]
        lines += ["", brief["staff_review"], ""]
    lines += trend_section(result)
    lines += ["## How this was produced", ""]
    lines += [f"- {step}" for step in result["trace"]]
    return "\n".join(lines) + "\n"


def trend_section(result):
    """Topics staff may want to check. None of them is a verified trend."""
    reviews = result.get("trend_reviews", [])
    lines = ["## Topics to check", "",
             "A small search sample, not a trending chart. Watch the video before using an idea.", ""]
    if not reviews:
        return lines + ["No topics had enough saved video evidence this week.", ""]
    for review in [r for r in reviews if r["decision"] != "reject"][:5]:
        lines += [f"### {review['label']} ({review['decision']})", "", review["reason"], ""]
        if review.get("creative_draft"):
            lines += [f"Unverified idea: {review['creative_draft']['hook']}", ""]
        if review.get("language_note"):
            lines += [review["language_note"], ""]
        videos = {video["source_url"]: video for video in review.get("evidence", [])}
        for url in review["evidence_urls"][:3]:
            video = videos.get(url)
            lines += [f"- {url}" + (f" ({label(video)})" if video else "")]
            if video and video.get("translation"):
                lines += [f"  Caption translated by AI: {video['translation']}"]
        lines += [""]
    return lines


def split_message(text, size=1900):
    """Cut a long report into chat-sized parts, keeping whole lines."""
    parts = []
    current = ""
    for line in text.splitlines(keepends=True):
        while len(line) > size:
            if current:
                parts.append(current)
                current = ""
            parts.append(line[:size])
            line = line[size:]
        if len(current) + len(line) > size:
            parts.append(current)
            current = ""
        current += line
    if current:
        parts.append(current)
    return parts


def notify(text, html=None):
    """Send text by email, Telegram, Slack or Discord, whichever is set. Return True if sent.
    Only email can show the HTML version."""
    sent = send_email(text, html)
    sent = send_telegram(text) or sent
    url = os.getenv("WUSHILAND_WEBHOOK_URL", "").strip()
    if not url:
        return sent
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in WEBHOOK_HOSTS:
        raise ValueError("WUSHILAND_WEBHOOK_URL must be a Slack or Discord HTTPS webhook.")
    for part in split_message(text):
        post(url, parsed.hostname, part)
    return True


def send_email(text, html=None):
    """Send one email through an SMTP account kept for this app."""
    sender = os.getenv("WUSHILAND_EMAIL_FROM", "").strip()
    password = os.getenv("WUSHILAND_EMAIL_PASSWORD", "").replace(" ", "")
    to = [item.strip() for item in os.getenv("WUSHILAND_EMAIL_TO", "").split(",") if item.strip()]
    if not sender and not password and not to:
        return False
    if not password or not to or not all(EMAIL.fullmatch(item) for item in [sender, *to]):
        raise ValueError("Set WUSHILAND_EMAIL_FROM, WUSHILAND_EMAIL_PASSWORD and WUSHILAND_EMAIL_TO correctly.")
    message = EmailMessage()
    message["From"] = sender
    message["To"] = ", ".join(to)
    # The first line of the report or alert becomes the subject.
    message["Subject"] = (text.strip().splitlines() or ["Video briefs"])[0].lstrip("# ")[:150]
    message.set_content(text)
    if html:
        message.add_alternative(html, subtype="html")
    host = os.getenv("WUSHILAND_SMTP_HOST", "").strip() or "smtp.gmail.com"
    try:
        with smtplib.SMTP_SSL(host, 465, timeout=30, context=ssl.create_default_context()) as server:
            server.login(sender, password)
            server.send_message(message)
    except (smtplib.SMTPException, OSError):
        # Server replies can repeat account details, so they are left out.
        raise ValueError("The email could not be delivered.") from None
    return True


def send_telegram(text):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token and not chat:
        return False
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token) or not re.fullmatch(r"-?\d+|@\w+", chat):
        raise ValueError("Set both TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID correctly.")
    for part in split_message(text, 3900):
        body = {"chat_id": chat, "text": part, "disable_web_page_preview": True}
        request = Request(f"https://api.telegram.org/bot{token}/sendMessage",
                          data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=30):
                pass
        except (HTTPError, URLError, TimeoutError):
            # The address holds the secret token, so it is left out of the message.
            raise ValueError("The Telegram message could not be delivered.") from None
    return True


def post(url, host, text):
    if host == "discord.com":
        body = {"content": text, "allowed_mentions": {"parse": []}}
    else:
        # Escape characters Slack would read as links or mentions.
        safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        body = {"text": safe}
    request = Request(url, data=json.dumps(body).encode("utf-8"),
                      headers={"Content-Type": "application/json", "User-Agent": "weekly-report"})
    try:
        with urlopen(request, timeout=30):
            pass
    except (HTTPError, URLError, TimeoutError):
        # The address is a secret, so it is left out of the message.
        raise ValueError("The notification could not be delivered.") from None


def run(start, reports, today, notes=()):
    """Generate one week and save the report files."""
    has_key = bool(os.getenv("ANTHROPIC_API_KEY", "").strip())
    planner = AgentPlanner(recent_ideas=recent_ideas(start, reports.parent),
                           recent_drinks=recent_drinks(start, reports.parent)) if has_key else None
    result = generate(start, as_of=today, planner=planner, reviewer=review_trends if has_key else None,
                      critic=score_briefs if has_key else None, translator=translate if has_key else None,
                      live_weather=os.getenv("WUSHILAND_LIVE_WEATHER") == "1")
    if not has_key:
        result["trace"].append("ANTHROPIC_API_KEY is missing, so no model was used.")
    result["trace"].extend(notes)
    report = build_report(result, budget.spent_this_month(), budget.monthly_cap(), notes)
    reports.mkdir(parents=True, exist_ok=True)
    path = reports / f"week-{start}.md"
    path.write_text(report, encoding="utf-8")
    path.with_suffix(".json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result, path


def already_done(path):
    """True when this week already has an agent report, so we do not pay twice."""
    try:
        return json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))["mode"] != "Templates"
    except (OSError, ValueError, KeyError, TypeError):
        return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weeks-ahead", type=int, default=0, choices=range(0, 5))
    parser.add_argument("--force", action="store_true", help="Run again even if this week has a report")
    parser.add_argument("--collect", action="store_true", help="Collect new videos first (spends Apify credit)")
    parser.add_argument("--runtime", default=str(ROOT / "runtime"))
    args = parser.parse_args(argv)
    today = datetime.now(ET).date()
    start = week_start(today, args.weeks_ahead)
    runtime = Path(args.runtime)
    reports = runtime / "reports"
    path = reports / f"week-{start}.md"
    if already_done(path) and not args.force:
        print(f"A report for {start} already exists. Use --force to run again.")
        return 0
    notes = []
    if args.collect:
        try:
            notes = collect(runtime)[2]
        except (ApifyError, OSError) as error:
            # A failed collection must not stop the report.
            notes = [f"New collection failed, so saved data is used. {error}"]
    try:
        # Use the newest saved collection, if there is one.
        with saved_data(runtime):
            result, path = run(start, reports, today, notes)
        # A temporary runner loses its files, so the message itself carries the briefs.
        sent = notify(*weekly_email(result, budget.spent_this_month(), budget.monthly_cap(), notes))
    except (ValueError, OSError) as error:
        print(f"Weekly run failed: {error}", file=sys.stderr)
        try:
            notify(f"The weekly brief run for {start} failed. Please check it.")
        except ValueError:
            pass
        return 1
    # Report contents stay out of logs.
    print(f"Saved {path} ({result['mode']}, {len(result['briefs'])} briefs). Notified: {sent}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
