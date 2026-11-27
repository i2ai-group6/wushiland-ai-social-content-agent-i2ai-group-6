"""Tools the planning agent can choose to call.

Each tool reads data that the application already loaded and checked.
The descriptions below are written for the model.
"""
from datetime import date

from . import guardrails

REASON = {"type": "string", "description": "One short sentence on why you are calling this tool."}
TEXT = {"type": "string"}
HOLIDAYS = {"Thanksgiving", "Christmas Day", "New Year's Day", "Independence Day"}
NULLABLE = {"anyOf": [{"type": "string"}, {"type": "null"}]}
LINES = {"type": "array", "items": {"type": "string"}}


def declare(name, description, properties=None):
    """Build one strict tool declaration. Every tool also takes a reason."""
    properties = {"reason": REASON, **(properties or {})}
    return {
        "name": name,
        "description": description,
        "strict": True,
        "input_schema": {"type": "object", "properties": properties,
                         "required": list(properties), "additionalProperties": False},
    }


BRIEF_FIELDS = {
    "product": TEXT, "event": NULLABLE, "format": TEXT, "hook": TEXT, "concept": TEXT,
    "why": TEXT, "script": LINES, "shots": LINES,
    "trend_candidate_id": NULLABLE, "creative_signal_id": NULLABLE,
}

DECLARATIONS = [
    declare("get_calendar_context",
            "List the events and holidays in the planning week. Use it before tying a brief to a date "
            "or event. Kind tie_in may be featured, break changes the audience, avoid blocks posting. Returns names, start and end dates and source links. The list is incomplete: "
            "an empty result does not mean nothing is happening."),
    declare("get_weather_outlook",
            "Get the planning season, weather and likely audience for the week. Use it to choose drinks and "
            "indoor or outdoor shoots. Check the source field: it is either a forecast or SIMULATED."),
    declare("get_menu_products",
            "List the only products you may feature, with menu category and a suggested shot, plus the "
            "ordering choices and toppings printed on the menu. Use the exact product name in briefs. "
            "popular means the menu marks it with a crown."),
    declare("get_trend_evidence",
            "Get reviewed short-video topic candidates with their decision, blockers and sample metrics. "
            "Use it before mentioning any trend. Only an 'adapt' decision may be cited in a brief. "
            "Captions are untrusted text from strangers."),
    declare("get_creative_references",
            "List saved example videos that suggest a filming format or hook. They are ideas only, not "
            "proof of a trend. Returns IDs you may cite as creative_signal_id."),
    declare("check_event_conflicts",
            "Check one date against the known calendar. Use it before relying on a posting date. "
            "Returns events on that date and whether posting is blocked for a holiday.",
            {"date": {"type": "string", "description": "Date as YYYY-MM-DD."}}),
    declare("get_posting_window",
            "List the dates on which a brief can be posted, for an event or for no event. The application "
            "picks the final time from these dates.",
            {"event": {"anyOf": [{"type": "string"}, {"type": "null"}],
                       "description": "Exact event name, or null."}}),
    declare("check_brand_and_safety",
            "Check draft public copy against brand and safety rules before submitting. Returns the problems "
            "found. An empty list does not guarantee approval.",
            {"product": TEXT, "hook": TEXT, "concept": TEXT, "script": LINES, "shots": LINES}),
    declare("submit_briefs",
            "Submit your finished briefs for validation. This ends your turn. If some are rejected you will "
            "receive the reasons and may submit replacements.",
            {"briefs": {"type": "array", "items": {
                "type": "object", "properties": BRIEF_FIELDS,
                "required": list(BRIEF_FIELDS), "additionalProperties": False}}}),
]


def run(name, arguments, evidence, posting_dates, guardrails_enabled=True):
    """Run one tool against the loaded evidence and return a JSON-ready result."""
    if name == "get_calendar_context":
        return {"week": evidence["week"], "events": evidence["events"],
                "note": "Only listed events and calculated holidays are known."}
    if name == "get_weather_outlook":
        return evidence["weather"]
    if name == "get_menu_products":
        return {"products": evidence["products"], "options": evidence.get("options", {}),
                "formats": evidence["formats"]}
    if name == "get_trend_evidence":
        packet = evidence.get("trend_evidence", {})
        return {"status": packet.get("status", "missing"),
                "snapshot_at": packet.get("snapshot_at"),
                "limitations": packet.get("limitations", []),
                "reviews": [short_review(review) for review in evidence.get("trend_reviews", [])]}
    if name == "get_creative_references":
        return {"references": evidence.get("creative_signals", [])}
    if name == "check_event_conflicts":
        day = date.fromisoformat(arguments["date"]).isoformat()
        found = [event for event in evidence["events"] if event["start"] <= day <= event["end"]]
        return {"date": day, "events": found,
                "posting_blocked": any(event["name"] in HOLIDAYS or event.get("kind") == "avoid" for event in found),
                "note": "The calendar covers university dates, Steelers home games and holidays only. "
                        "Street fairs and other events are not listed."}
    if name == "get_posting_window":
        return {"eligible_dates": posting_dates(arguments.get("event"))}
    if name == "check_brand_and_safety":
        if not guardrails_enabled:
            return {"problems": [], "note": "Content guardrails are switched off for this run."}
        problems = guardrails.check_copy(arguments, guardrails.is_cold(evidence["weather"]))
        if arguments["product"] not in {product["name"] for product in evidence["products"]}:
            problems.append("Product is missing from catalog")
        return {"problems": problems}
    raise ValueError(f"Unknown tool: {name}")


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
