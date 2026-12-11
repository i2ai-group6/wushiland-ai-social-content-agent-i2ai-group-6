"""Local tools and a goal-driven weekly brief agent."""
import json
import random
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import guardrails
from .weather import apply_forecast
from .trend_review import load_trend_evidence, assess_trends

DATA = Path(__file__).parent / "data"
ET = ZoneInfo("America/New_York")
DAY = timedelta(days=1)
MAX_BRIEFS = 5
# Templates are weaker than agent drafts, so they only top up a plan below this.
MIN_BRIEFS = 3
# Each week also offers a few drinks that the menu does not mark as popular.
OTHER_DRINKS = 3
HOLIDAYS = {"Thanksgiving", "Christmas Day", "New Year's Day", "Independence Day"}
FORMATS = {
    "routine": ("Three stops, one tea break", "Cut from the outing to the storefront to the first sip."),
    "pour": ("A closer look at your tea break", "Open with a tight pour shot and cut to the finished drink."),
    "choice": ("Pick your next tea break", "Show two ways to frame the same drink, then ask viewers to pick a shot."),
    "pov": ("POV: You found your Oakland tea stop", "Film the approach and handoff from the customer's point of view."),
    "checklist": ("Add a tea stop to your Oakland plans", "Use three on-screen checklist beats ending with the drink."),
}
# What each format means, as the model and the chat see it.
FORMAT_GUIDE = {
    "routine": "Starts in the shop and ends on campus, such as a campus walkway or bench. One person carries "
               "the drink and films handheld. Do not name a building.",
    "pour": "A close look at the drink being made.",
    "choice": "Two options side by side that viewers pick between.",
    "pov": "Filmed from the customer's point of view.",
    "checklist": "Three on screen steps or points that end with the drink.",
}


def load(name):
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def calendar(start, end):
    # kind: tie_in (may be featured), break (changes the audience), avoid (never post that day).
    events = [{**event, "kind": event.get("kind", "tie_in")}
              for event in load("events") + load("campus_calendar")]
    for year in range(start.year, end.year + 1):
        november = date(year, 11, 1)
        thanksgiving = november + DAY * ((3 - november.weekday()) % 7 + 21)
        holidays = [
            ("New Year's Day", date(year, 1, 1)),
            ("National Tartan Day", date(year, 4, 6)),
            ("Independence Day", date(year, 7, 4)),
            ("Thanksgiving", thanksgiving),
            ("Christmas Day", date(year, 12, 25)),
        ]
        for name, day in holidays:
            source = ("https://www.govinfo.gov/app/details/BILLS-105sres155rs"
                      if name == "National Tartan Day"
                      else "https://www.opm.gov/policy-data-oversight/pay-leave/federal-holidays/")
            events.append({"name": name, "start": str(day), "end": str(day), "source": source, "kind": "tie_in"})
    return sorted(
        (event for event in events if event["start"] <= str(end) and event["end"] >= str(start)),
        key=lambda event: event["start"],
    )


def overlap_days(event, start, end):
    first = max(start, date.fromisoformat(event["start"]))
    last = min(end, date.fromisoformat(event["end"]))
    return (last - first).days + 1


def seasonal_weather(start):
    midpoint = start + DAY * 3
    month = midpoint.month
    season, condition, temperature = {
        12: ("winter", "cold", 34), 1: ("winter", "cold", 31), 2: ("winter", "cold", 36),
        3: ("spring", "cool", 47), 4: ("spring", "rainy", 56), 5: ("spring", "mild", 66),
        6: ("summer", "warm", 77), 7: ("summer", "hot", 84), 8: ("summer", "warm", 81),
        9: ("fall", "mild", 72), 10: ("fall", "cool", 59), 11: ("fall", "cool", 48),
    }[month]
    break_proxy = month in (6, 7) or month == 12 and midpoint.day >= 20 or month == 1 and midpoint.day <= 10
    audience = "Oakland neighbors and local workers" if break_proxy else "CMU students and Oakland visitors"
    return {"season": season, "condition": condition, "fahrenheit": temperature,
            "audience": audience, "break_proxy": break_proxy, "source": "Simulated Pittsburgh weather and approximate break windows"}


def blocked_dates(events):
    """Days with no posting: major holidays and every day of an event to avoid."""
    blocked = set()
    for item in events:
        if item["name"] in HOLIDAYS or item.get("kind") == "avoid":
            first = date.fromisoformat(item["start"])
            length = (date.fromisoformat(item["end"]) - first).days
            blocked.update(first + DAY * offset for offset in range(length + 1))
    return blocked


def posting_window(start, end, events, event, as_of, attempt, taken=()):
    earliest = max(start, as_of)
    if event and date.fromisoformat(event["end"]) < earliest:
        return None
    last = min(end, date.fromisoformat(event["end"])) if event else end
    preferred = max(earliest, date.fromisoformat(event["start"]) - DAY) if event else earliest
    if event and event.get("kind") == "avoid":
        return None
    blocked = blocked_dates(events)
    candidates = [preferred + DAY * offset for offset in range((last - preferred).days + 1)
                  if preferred + DAY * offset not in blocked]
    # Late in the day, today's posting times have already passed.
    now = datetime.now(ET)
    if now.hour >= 12:
        candidates = [day for day in candidates if day != now.date()]
    if not candidates:
        return None
    index = min(attempt, len(candidates) - 1)
    # Prefer a day that no other brief uses, starting from the usual choice.
    day = next((day for day in candidates[index:] + candidates[:index] if day not in taken), candidates[index])
    return datetime.combine(day, datetime.strptime("15:00" if attempt % 2 == 0 else "12:00", "%H:%M").time(), ET)


def taken_days(briefs):
    return {datetime.fromisoformat(brief["posting_time"]).date() for brief in briefs}


def seasonal_catalog(catalog, weather):
    """In cold weeks, leave out ice cream drinks. Other drinks may be shown as staff make them,
    including ice. A drink is shown hot only when the menu marks it hot (the red cup icon)."""
    if not guardrails.is_cold(weather):
        return catalog
    return [product for product in catalog if product.get("category") != "Ice Cream Drinks"]


def week_drinks(start, catalog, recent=(), cold=False):
    """The drinks the agent may choose from this week: every popular drink (a crown on the menu)
    and a few others drawn by lot, without recently planned drinks. The same week and history
    always give the same list."""
    draw = random.Random(str(start))
    pool = [product for product in catalog if product["name"] not in set(recent)]
    popular = [product for product in pool if product.get("popular")]
    others = [product for product in pool if not product.get("popular")]
    # In cold weeks, prefer drinks that can be served hot, when enough of them are left.
    hot_others = [product for product in others if product.get("hot")]
    if cold and len(hot_others) >= OTHER_DRINKS:
        others = hot_others
    chosen = popular + draw.sample(others, min(OTHER_DRINKS, len(others)))
    # Mixed order, so no category always comes first.
    draw.shuffle(chosen)
    return [{"name": product["name"], "category": product["category"], "popular": bool(product.get("popular")),
             "hot": bool(product.get("hot"))} for product in chosen]


def variety_problem(product, evidence, approved):
    """Why this drink would make the plans too alike, or None."""
    shortlist = evidence.get("drink_shortlist")
    if not shortlist:
        return None
    used = {brief["product"] for brief in approved}
    name = product["name"]
    if name in used or name not in {item["name"] for item in shortlist}:
        free = ", ".join(item["name"] for item in shortlist if item["name"] not in used)
        return f"{name}: use a drink that no other brief uses, from this week's list: {free}."
    return None


def brand_review(brief, catalog, enabled=True):
    problems = []
    # Structure checks always run. Content rules can be switched off for comparison.
    if brief["product"] not in {product["name"] for product in catalog}:
        problems.append("Product is missing from catalog")
    if len(brief["shots"]) != 3 or len(brief["script"]) != 3:
        problems.append("Brief does not contain three production beats")
    if enabled:
        problems += guardrails.check_copy(brief)
        problems += guardrails.check_notes(brief["rationale"])
    return problems


def draft_brief(product, format_name, event, weather, window):
    hook, direction = FORMATS[format_name]
    occasion = event["name"] if event else f"a {weather['season']} afternoon in Oakland"
    if event:
        hook = f"{occasion} tea break: {hook}"
    elif weather["break_proxy"]:
        hook = f"Staying in Oakland this break? {hook}"
    weather_direction = ("Keep the shoot indoors."
                         if weather["condition"] in {"rainy", "cold"} else "Use daylight near the storefront.")
    seasonal_fit = (product["profile"] == "refreshing") == (weather["condition"] in {"warm", "hot"})
    rank = (2 if event else 0) + int(seasonal_fit)
    return {
        "product": product["name"], "format": format_name, "hook": hook,
        "concept": f"{direction} Feature {product['name']} around {occasion}. {weather_direction}",
        "script": [f'0-3s. On screen: "{hook}". Voice: none. Action: show the storefront or counter.',
                   f'3-10s. On screen: "{product["name"]}". Voice: none. Action: staff prepare and hand over the drink.',
                   '10-15s. On screen: "Save this for your next Oakland tea break." Voice: none. Action: hold on the drink.'],
        "shots": ["Camera: eye level, phone still. Show: the storefront or counter. Length: 3 seconds.",
                  f"Camera: close up, phone still. Show: {product['shot']} Length: 7 seconds.",
                  "Camera: close up, phone still. Show: the drink with the storefront name. Length: 5 seconds."],
        "posting_time": window.isoformat(), "audience": weather["audience"], "score": rank,
        "rationale": [f"Audience: {weather['audience']}.",
                      f"{weather.get('label', 'Simulated')} {weather['condition']} weather ({weather['fahrenheit']}°F). {weather_direction}",
                      "Drink profile matches the seasonal preference." if seasonal_fit else "Adds variety to the drink lineup.",
                      ("Event tie-in: " + occasion + ".") if event else "An Oakland concept that works without an event."],
        "sources": [product["source"]] + ([event["source"]] if event else []),
        "staff_review": "Confirm Pittsburgh availability, hours, filming consent and HQ approval before publishing.",
    }


def generate(start, *, as_of=None, planner=None, reviewer=None, guardrails_enabled=True, live_weather=False, critic=None,
             translator=None):
    """Gather evidence and pursue up to five distinct briefs for staff review."""
    as_of = as_of or datetime.now(ET).date()
    end = start + DAY * 6
    if end < as_of:
        raise ValueError("Choose a week that includes today or a future date.")
    events = calendar(start, end)
    weather = seasonal_weather(start)
    # A campus break that covers most of the week changes who the videos are for.
    if any(event["kind"] == "break" and overlap_days(event, start, end) >= 4 for event in events):
        weather.update(break_proxy=True, audience="Oakland neighbors and local workers")
    if live_weather:
        weather = apply_forecast(weather, start, end)
    catalog = seasonal_catalog(load("products"), weather)
    trace = ["Read the calendar, seasonal scenario, and product catalog."]
    trend_packet = load_trend_evidence(as_of, trace)
    trend_reviews = assess_trends(trend_packet, catalog, reviewer, trace, guardrails_enabled)
    if translator:
        try:
            translator([clip for review in trend_reviews for clip in review["evidence"]])
        except ValueError as error:
            trace.append(f"Captions were not translated. {error}")
    briefs = []
    if planner:
        briefs = model_briefs(planner, start, end, as_of, events, weather, catalog, trace,
                              trend_packet, trend_reviews, guardrails_enabled,
                              critic if guardrails_enabled else None)
    model_count = len(briefs)
    event_options = [event for event in events if event["kind"] == "tie_in" and event["name"] not in HOLIDAYS]
    event_options += [event for event in events if event["name"] in HOLIDAYS]
    wanted = MAX_BRIEFS
    if model_count >= MIN_BRIEFS:
        wanted = model_count
        if model_count < MAX_BRIEFS:
            trace.append(f"Kept {model_count} agent briefs without adding templates.")
    for attempt, format_name in enumerate(FORMATS):
        if len(briefs) >= wanted:
            break
        if any(brief["format"] == format_name for brief in briefs):
            continue
        event = event_options[attempt % len(event_options)] if event_options else None
        window = posting_window(start, end, events, event, as_of, attempt, taken_days(briefs))
        if window is None and event:
            trace.append(f"Switched {format_name} to evergreen timing because its event window was unavailable.")
            event = None
            window = posting_window(start, end, events, None, as_of, attempt, taken_days(briefs))
        if window is None:
            trace.append(f"Skipped {format_name}: no eligible posting date.")
            continue
        warm = weather["condition"] in {"warm", "hot"}
        ordered = sorted(catalog, key=lambda product: (product["profile"] == "refreshing") != warm)
        if guardrails.is_cold(weather):
            ordered.sort(key=lambda product: not product.get("hot"))
        used = {brief["product"] for brief in briefs}
        ordered.sort(key=lambda product: product["name"] in used)
        for product in ordered:
            brief = draft_brief(product, format_name, event, weather, window)
            problems = brand_review(brief, catalog, guardrails_enabled)
            if problems:
                trace.append(f"Rejected {format_name} with {product['name']}: {', '.join(problems)}.")
                continue
            briefs.append(brief)
            break
        if len(briefs) >= wanted:
            break
    checks = "rule-based review" if guardrails_enabled else "structure checks only (guardrails OFF)"
    trace.append(f"Approved {len(briefs)} of {MAX_BRIEFS} requested briefs after {checks}.")
    if not briefs:
        trace.append("No eligible posting date remains in this week. Choose another week.")
    mode = "LLM-assisted" if model_count == len(briefs) and model_count else "Mixed" if model_count else "Templates"
    return {"start": str(start), "end": str(end), "as_of": str(as_of), "mode": mode,
            "events": events, "weather": weather, "guardrails_enabled": guardrails_enabled,
            "briefs": sorted(briefs, key=lambda brief: -(brief["score"] + brief.get("brand_score", 0))), "trace": trace,
            "trend_evidence": trend_packet, "trend_reviews": trend_reviews}


def model_briefs(planner, start, end, as_of, events, weather, catalog, trace, trend_packet, trend_reviews,
                 guardrails_enabled=True, critic=None):
    evidence = {"week": [str(start), str(end)], "planning_date": str(as_of),
                "events": events, "weather": weather, "products": catalog, "options": load("menu_options"),
                "formats": FORMAT_GUIDE, "trend_evidence": trend_packet, "trend_reviews": trend_reviews}
    # A staff request replaces the shortlist, so staff can ask for any drink.
    recent = getattr(planner, "recent_drinks", None)
    if recent is not None and not planner.staff_request:
        evidence["drink_shortlist"] = week_drinks(start, catalog, recent, guardrails.is_cold(weather))
    approved = []
    feedback = []
    for attempt in range(2):
        scored = len(approved)
        try:
            candidates = planner(evidence, feedback, [brief["format"] for brief in approved])
            trace.extend(planner_log(planner))
        except ValueError as error:
            trace.extend(planner_log(planner))
            trace.append(str(error))
            from .llm import ResponseFormatError
            if isinstance(error, ResponseFormatError) and attempt == 0:
                feedback = ['Return a complete JSON object matching the supplied schema. Keep every field concise.']
                trace.append('Retrying malformed model output once; no new collection.')
                continue
            break
        feedback = []
        for candidate in candidates[:MAX_BRIEFS]:
            brief, problem = validate_candidate(candidate, evidence, start, end, as_of, attempt, approved,
                                                guardrails_enabled)
            if problem:
                feedback.append(problem)
            else:
                approved.append(brief)
            if len(approved) == MAX_BRIEFS:
                break
        if critic:
            score_new_briefs(critic, approved, scored, feedback, trace)
        trace.append(f"Model round {attempt + 1}: {len(approved)} approved; {len(feedback)} rejected.")
        trace.extend(feedback)
        # Stop when the list is full, or when nothing needs fixing.
        if len(approved) == MAX_BRIEFS or not feedback and approved:
            return approved
    if len(approved) < MIN_BRIEFS:
        trace.append("Filled remaining slots with reviewed templates where possible.")
    return approved


def score_new_briefs(critic, approved, start_index, feedback, trace):
    """Score new drafts for brand fit. Weak ones go back once, then are dropped."""
    fresh = approved[start_index:]
    if not fresh:
        return
    try:
        scores = critic(fresh)
    except ValueError as error:
        trace.append(f"Brand scoring unavailable, so these drafts are not scored. {error}")
        return
    for brief in fresh:
        verdict = scores.get(brief["format"])
        if not verdict:
            trace.append(f"No brand score returned for {brief['format']}.")
            continue
        score, reason = verdict
        if score <= 2:
            approved.remove(brief)
            feedback.append(f"{brief['format']}: brand fit {score}/5. {reason}")
        else:
            brief["brand_score"] = score
            brief["rationale"].append(f"Brand fit (model score, draft rubric): {score}/5. {reason}")


def planner_log(planner):
    """Tool calls recorded by an agent planner, if it keeps any."""
    drain = getattr(planner, "drain_log", None)
    return drain() if drain else []


def validate_candidate(candidate, evidence, start, end, as_of, attempt, approved,
                       guardrails_enabled=True):
    if not isinstance(candidate, dict):
        return None, "Each proposed brief must be a JSON object."
    catalog, events, weather = evidence["products"], evidence["events"], evidence["weather"]
    product = next((item for item in catalog if item["name"] == candidate.get("product")), None)
    event_name = candidate.get("event")
    event = next((item for item in events if item["name"] == event_name), None)
    format_name = candidate.get("format")
    if (not product or (event_name is not None and not event)
            or not isinstance(format_name, str) or format_name not in FORMATS or any(brief["format"] == format_name for brief in approved)):
        return None, "Choose an exact catalog product, an available event or null, and an unused format."
    problem = variety_problem(product, evidence, approved)
    if problem:
        return None, problem
    fields = ("hook", "concept", "why")
    lists = ("script", "shots")
    if any(not valid_text(candidate.get(field)) for field in fields):
        return None, "Provide a concise hook, concept, and evidence-based reason."
    for field in lists:
        values = candidate.get(field)
        if not isinstance(values, list) or len(values) != 3 or not all(map(valid_text, values)):
            return None, "Provide exactly three text beats for both script and shots."
    window = posting_window(start, end, events, event, as_of, attempt + len(approved), taken_days(approved))
    if window is None:
        return None, "The event has no eligible posting window. Try another event or use null."
    brief = draft_brief(product, format_name, event, weather, window)
    brief.update({field: candidate[field] for field in ("hook", "concept")})
    # Each beat stays on one line, so staff can edit them line by line.
    brief.update({field: [" ".join(line.split()) for line in candidate[field]] for field in lists})
    if format_name == "routine":
        # This format goes outside, so the template note about staying indoors does not apply.
        brief["rationale"] = [note.replace("Keep the shoot indoors.", "Check the weather before filming outdoors.")
                              for note in brief["rationale"]]
    brief["rationale"].append(candidate["why"])
    trend_id = candidate.get('trend_candidate_id')
    if trend_id is not None:
        review = next((r for r in evidence.get('trend_reviews', []) if r['candidate_id'] == trend_id), None)
        if not review or review['decision'] != 'adapt' or review['product'] != product['name']:
            return None, 'Use only an eligible adapt decision with its exact reviewed product, or set trend_candidate_id to null.'
        brief['sources'].extend(review['evidence_urls'])
        brief['rationale'].append('Trend adaptation: ' + review['reason'])
        brief['trend_candidate_id'] = trend_id
    else:
        brief['trend_candidate_id'] = None
    problems = brand_review(brief, catalog, guardrails_enabled)
    if problems:
        return None, f"{format_name}: " + ", ".join(problems)
    return brief, None


def valid_text(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 600
