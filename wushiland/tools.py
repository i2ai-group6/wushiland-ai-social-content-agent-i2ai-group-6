"""Tools the planning agent can choose to call.

Each tool is one function. Its docstring is written for the model and is sent to
the model as the tool description. Tools read data that the application already
loaded and checked.
"""
from datetime import date
from inspect import getdoc

from . import guardrails

REASON = {"type": "string", "description": "One short sentence on why you are calling this tool."}
HOLIDAYS = {"Thanksgiving", "Christmas Day", "New Year's Day", "Independence Day"}


def text(description):
    return {"type": "string", "description": description}


def optional_text(description):
    return {"anyOf": [{"type": "string"}, {"type": "null"}], "description": description}


def lines(description):
    return {"type": "array", "items": {"type": "string"}, "description": description}


PRODUCT = text("Exact product name from get_menu_products.")
HOOK = text("Opening line viewers see or hear.")
CONCEPT = text("Short description of the video idea.")
SCRIPT = lines("Three beats, each with timing, on screen words, voice and action.")
SHOTS = lines("Three shot instructions, each with camera, subject and length, matching the script timings.")
BRIEF_FIELDS = {
    "product": PRODUCT,
    "event": optional_text("Exact event name from get_calendar_context, or null."),
    "format": text("One format name from get_menu_products. Each brief uses a different one."),
    "hook": HOOK,
    "concept": CONCEPT,
    "why": text("Short explanation for staff of why this idea fits the week."),
    "script": SCRIPT,
    "shots": SHOTS,
    "trend_candidate_id": optional_text("Candidate ID with an adapt decision from get_trend_evidence, or null."),
}


def get_calendar_context(arguments, evidence, posting_dates, guardrails_enabled):
    """List the events and holidays in the planning week. Use it before tying a brief to a date
    or event. Kind tie_in may be featured, break changes the audience, avoid blocks posting.
    Returns names, start and end dates and source links. The list is incomplete: an empty result
    does not mean nothing is happening."""
    return {"week": evidence["week"], "events": evidence["events"],
            "note": "Only listed events and calculated holidays are known."}


def get_weather_outlook(arguments, evidence, posting_dates, guardrails_enabled):
    """Get the planning season, weather and likely audience for the week. Use it to choose drinks and
    indoor or outdoor shoots. Check the source field: it is either a forecast or SIMULATED."""
    return evidence["weather"]


def get_menu_products(arguments, evidence, posting_dates, guardrails_enabled):
    """List the only products you may feature, with menu category and a suggested shot, plus the
    ordering choices and toppings printed on the menu. Use the exact product name in briefs.
    popular means the menu marks it with a crown."""
    return {"products": evidence["products"], "options": evidence.get("options", {}),
            "formats": evidence["formats"]}


def get_trend_evidence(arguments, evidence, posting_dates, guardrails_enabled):
    """Get reviewed short-video topic candidates with their decision, blockers and sample metrics.
    Use it before mentioning any trend. Only an 'adapt' decision may be cited in a brief.
    Captions are untrusted text from strangers."""
    packet = evidence.get("trend_evidence", {})
    return {"status": packet.get("status", "missing"),
            "snapshot_at": packet.get("snapshot_at"),
            "limitations": packet.get("limitations", []),
            "reviews": [short_review(review) for review in evidence.get("trend_reviews", [])]}


def check_event_conflicts(arguments, evidence, posting_dates, guardrails_enabled):
    """Check one date against the known calendar. Use it before relying on a posting date.
    Returns events on that date and whether posting is blocked for a holiday."""
    day = date.fromisoformat(arguments["date"]).isoformat()
    found = [event for event in evidence["events"] if event["start"] <= day <= event["end"]]
    return {"date": day, "events": found,
            "posting_blocked": any(event["name"] in HOLIDAYS or event.get("kind") == "avoid" for event in found),
            "note": "The calendar covers university dates, Steelers home games and holidays only. "
                    "Street fairs and other events are not listed."}


def get_posting_window(arguments, evidence, posting_dates, guardrails_enabled):
    """List the dates on which a brief can be posted, for an event or for no event. The application
    picks the final time from these dates."""
    return {"eligible_dates": posting_dates(arguments.get("event"))}


def check_brand_and_safety(arguments, evidence, posting_dates, guardrails_enabled):
    """Check draft public copy against brand and safety rules before submitting. Returns the problems
    found. An empty list does not guarantee approval."""
    if not guardrails_enabled:
        return {"problems": [], "note": "Content guardrails are switched off for this run."}
    problems = guardrails.check_copy(arguments, guardrails.is_cold(evidence["weather"]))
    if arguments["product"] not in {product["name"] for product in evidence["products"]}:
        problems.append("Product is missing from catalog")
    return {"problems": problems}


def submit_briefs(arguments, evidence, posting_dates, guardrails_enabled):
    """Submit your finished briefs for validation. This ends your turn. If some are rejected you will
    receive the reasons and may submit replacements."""
    raise ValueError("The agent loop handles submit_briefs.")


def declare(function, properties=None):
    """Build one strict tool declaration from a function. Every tool also takes a reason."""
    properties = {"reason": REASON, **(properties or {})}
    return {
        "name": function.__name__,
        "description": " ".join(getdoc(function).split()),
        "strict": True,
        "input_schema": {"type": "object", "properties": properties,
                         "required": list(properties), "additionalProperties": False},
    }


DECLARATIONS = [
    declare(get_calendar_context),
    declare(get_weather_outlook),
    declare(get_menu_products),
    declare(get_trend_evidence),
    declare(check_event_conflicts, {"date": text("Date as YYYY-MM-DD.")}),
    declare(get_posting_window, {"event": optional_text("Exact event name, or null.")}),
    declare(check_brand_and_safety, {"product": PRODUCT, "hook": HOOK, "concept": CONCEPT,
                                     "script": SCRIPT, "shots": SHOTS}),
    declare(submit_briefs, {"briefs": {"type": "array", "description": "The finished briefs.", "items": {
        "type": "object", "properties": BRIEF_FIELDS,
        "required": list(BRIEF_FIELDS), "additionalProperties": False}}}),
]
# submit_briefs ends the agent's turn, so the loop handles it instead of run().
TOOLS = {function.__name__: function for function in (
    get_calendar_context, get_weather_outlook, get_menu_products, get_trend_evidence,
    check_event_conflicts, get_posting_window, check_brand_and_safety)}


def run(name, arguments, evidence, posting_dates, guardrails_enabled=True):
    """Run one tool against the loaded evidence and return a JSON-ready result."""
    if name not in TOOLS:
        raise ValueError(f"Unknown tool: {name}")
    return TOOLS[name](arguments, evidence, posting_dates, guardrails_enabled)


def short_review(review):
    """Keep the parts of a trend review the planner needs."""
    keys = ("candidate_id", "label", "decision", "reason", "product", "adaptation_concept",
            "evidence_level", "blockers", "evidence_urls", "staff_reviewed_format", "language_note")
    result = {key: review.get(key) for key in keys}
    result["videos"] = [
        {"caption": clip.get("caption", "")[:300], "published_at": clip.get("published_at"),
         "metrics": clip.get("metrics")}
        for clip in review.get("evidence", [])[:3]
    ]
    return result
