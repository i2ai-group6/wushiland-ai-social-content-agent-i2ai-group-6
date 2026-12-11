"""How the staff page looks: small HTML pieces built from saved plans.

Every value that comes from a plan, a caption or a model is escaped before it is shown,
so text written by strangers or by the model is displayed, never run or turned into
links. The page shows these pieces with st.html, which does not read Markdown.
Layout and colours live in ui.css. Photos are served from static/img.
"""
import re
from datetime import date, datetime, timedelta
from functools import lru_cache
from html import escape
from pathlib import Path
from urllib.parse import quote, urlsplit

from .agent import HOLIDAYS, blocked_dates
from .language import counts

IMAGES = "app/static/img/"
CSS = Path(__file__).with_name("ui.css")
# Menu board order. Each category has a cup photo cut from the menu screens.
CATEGORY_ORDER = ("Brew Tea", "Milk Tea", "Ice Cream Drinks", "Foam Drinks", "Tea Latte",
                  "Fresh Fruit Tea", "Matcha Drinks", "Yakult Drinks", "Brown Sugar Drinks")
FORMAT_NAMES = {"routine": "Routine", "pour": "Pour", "choice": "Choice", "pov": "POV",
                "checklist": "Checklist", "other": "Other"}
DECISIONS = {"adapt": ("good", "check", "Adapt"), "watch": ("warn", "eye", "Watch"),
             "reject": ("neutral", "x", "Reject")}

# Simple line icons drawn for this page, on a 24 by 24 grid.
ICONS = {
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "x": '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    "eye": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/>'
           '<circle cx="12" cy="12" r="3"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "calendar": '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    "video": '<rect x="3" y="6.5" width="12.5" height="11" rx="2"/><path d="M15.5 10.5l5-3v9l-5-3z"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0013 0M12 17.5V21"/>',
    "person": '<circle cx="12" cy="8" r="3.5"/><path d="M5 20c1-3.5 3.8-5.5 7-5.5s6 2 7 5.5"/>',
    "star": '<path d="M12 3.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.3-4.1 5.9-.9z"/>',
    "crown": '<path d="M4 18h16M5 15.5L3.5 7.5l5 3.5L12 5l3.5 6 5-3.5-1.5 8z"/>',
    "alert": '<path d="M12 4L2.8 19.5h18.4z"/><path d="M12 10v4.5M12 17.2v.1"/>',
    "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.8v.1"/>',
    "leaf": '<path d="M5 19c0-8 5.5-13 14-14-1 8.5-6 14-14 14z"/><path d="M5 19l7-7"/>',
    "cup": '<path d="M6.5 7h11l-1.5 13.5h-8z"/><path d="M5.5 7h13M12 7l2.5-4"/>',
    "bolt": '<path d="M13 3L5 13.5h6L10 21l8-10.5h-6z"/>',
    "trend": '<path d="M3 17l6-6 4 4 8-8M15 7h6v6"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 018 0v3"/>',
    "pause": '<circle cx="12" cy="12" r="8.5"/><path d="M10 9v6M14 9v6"/>',
    "ban": '<circle cx="12" cy="12" r="8.5"/><path d="M6 6l12 12"/>',
    "spark": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/>',
    "dot": '<circle cx="12" cy="12" r="3"/>',
    "thermo": '<path d="M10 14.5V5a2 2 0 014 0v9.5a4 4 0 11-4 0z"/><path d="M12 9v7"/>',
    "people": '<circle cx="9" cy="8.5" r="3"/><path d="M3.5 19c.8-3 3-4.5 5.5-4.5s4.7 1.5 5.5 4.5"/>'
              '<circle cx="16.5" cy="9.5" r="2.5"/><path d="M16 14.5c2.3 0 4 1.3 4.5 4"/>',
    "send": '<path d="M12 16V4M7 9l5-5 5 5M5 20h14"/>',
}


def esc(value):
    return escape(str(value if value is not None else ""), quote=True)


def icon(name, size=16):
    """A decorative icon. st.html removes inline SVG, so the shape is a CSS mask in the text colour."""
    if name not in ICONS:
        raise KeyError(f"Unknown icon: {name}")
    return f'<i class="wl-i wl-i--{name}" style="width:{size}px;height:{size}px" aria-hidden="true"></i>'


def icon_rules():
    """One CSS rule per icon, with its drawing as a data URL."""
    rules = []
    for name, shape in ICONS.items():
        drawing = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' "
                   "stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'>"
                   + shape.replace('"', "'") + "</svg>")
        url = "data:image/svg+xml," + quote(drawing, safe="")
        rules.append(f'.wl-i--{name}{{-webkit-mask-image:url("{url}");mask-image:url("{url}")}}')
    return "\n".join(rules)


@lru_cache(maxsize=1)
def stylesheet():
    return "<style>" + CSS.read_text(encoding="utf-8") + "\n" + icon_rules() + "</style>"


# ---------- small facts shown in several places ----------

def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def cup_src(category):
    """The cup photo for a menu category, or None for a category the menu screens do not show."""
    return f"{IMAGES}cups/{slug(category)}.webp" if category in CATEGORY_ORDER else None


def cup(category, size="md", lazy=True):
    """A cup photo on a dark tile, like the menu board. Decorative, so it has no alt text."""
    src = cup_src(category)
    loading = ' loading="lazy"' if lazy else ""
    inner = (f'<img src="{src}" alt="" width="170" height="280" decoding="async"{loading}>'
             if src else icon("cup", 28))
    return f'<div class="wl-cup wl-cup--{size}">{inner}</div>'


def week_label(start, end, year=True):
    """Such as Dec 7 – 13, 2026. A month and its day never break across lines."""
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    opening = f"{first:%b} {first.day}"
    if first.year != last.year:
        return f"{opening}, {first.year} – {last:%b} {last.day}, {last.year}"
    closing = f"{last:%b} {last.day}" if first.month != last.month else str(last.day)
    return f"{opening} – {closing}" + (f", {last.year}" if year else "")


def clock(moment):
    return moment.strftime("%I:%M %p").lstrip("0")


def posting_label(value):
    moment = datetime.fromisoformat(value)
    return f"{moment:%a} {moment:%b} {moment.day} · {clock(moment)}"


def platform(url):
    host = urlsplit(str(url)).netloc.lower()
    return "TikTok" if "tiktok" in host else "Instagram" if "instagram" in host else "Video"


def chip(inner, variant=""):
    """A rounded label. inner is already escaped HTML."""
    return f'<span class="wl-chip{" wl-chip--" + variant if variant else ""}">{inner}</span>'


def status(kind, label, symbol=None):
    """A state shown with an icon and a word, never by colour alone."""
    symbol = symbol or {"good": "check", "warn": "alert", "bad": "x", "neutral": "info"}[kind]
    return f'<span class="wl-status wl-status--{kind}">{icon(symbol, 14)}{esc(label)}</span>'


def section(title, kicker="", note=""):
    kicker = f'<span class="wl-kicker">{esc(kicker)}</span>' if kicker else ""
    note = f"<p>{esc(note)}</p>" if note else ""
    return f'<div class="wl-section">{kicker}<h2>{esc(title)}</h2>{note}</div>'


def empty_state(title, note, symbol="cup"):
    return (f'<div class="wl-empty">{icon(symbol, 28)}<h3>{esc(title)}</h3>'
            f'<p>{esc(note)}</p></div>')


# ---------- script and shot lines ----------

BEAT = re.compile(r"^\s*(?P<time>\d+\s*[-–]\s*\d+\s*s)\b\.?\s*On screen:\s*(?P<screen>.*?)\s*"
                  r"Voice:\s*(?P<voice>.*?)\s*Action:\s*(?P<action>.*?)\s*$", re.IGNORECASE | re.DOTALL)
SHOT = re.compile(r"^\s*Camera:\s*(?P<camera>.*?)\s*Show:\s*(?P<show>.*?)\s*Length:\s*(?P<length>.*?)\s*$",
                  re.IGNORECASE | re.DOTALL)


def tidy(text):
    """One part of a beat without its closing full stop or surrounding quotes."""
    text = text.strip().rstrip(".").strip()
    if len(text) >= 2 and text[0] in "\"“" and text[-1] in "\"”":
        text = text[1:-1].strip()
    return text


def parse_beat(line):
    """Split a script line written to the brief template, or return None."""
    found = BEAT.match(str(line))
    if not found:
        return None
    voice = tidy(found["voice"])
    return {"time": re.sub(r"\s*[-–]\s*", "–", found["time"].replace(" ", "")),
            "screen": tidy(found["screen"]), "action": tidy(found["action"]),
            "voice": None if voice.lower() in ("none", "") else voice}


def parse_shot(line):
    """Split a shot line written to the brief template, or return None."""
    found = SHOT.match(str(line))
    if not found:
        return None
    length = tidy(found["length"])
    seconds = re.match(r"(\d+)\s*(s|sec|secs|second|seconds)\b", length, re.IGNORECASE)
    return {"camera": tidy(found["camera"]), "show": tidy(found["show"]),
            "length": f"{seconds[1]}s" if seconds else length}


def storyboard(brief):
    """The three beats side by side, each with the shot that films it."""
    beats, shots = brief.get("script") or [], brief.get("shots") or []
    cards = []
    for index in range(max(len(beats), len(shots))):
        beat = parse_beat(beats[index]) if index < len(beats) else None
        shot = parse_shot(shots[index]) if index < len(shots) else None
        rows = []
        if beat:
            frame = f'<div class="wl-frame"><span>On screen</span><p>{esc(beat["screen"])}</p></div>'
            voice = f"“{esc(beat['voice'])}”" if beat["voice"] else '<span class="wl-muted">No voice-over</span>'
            rows += [("mic", "Voice", voice), ("person", "Action", esc(beat["action"]))]
            timing = f'{icon("clock", 13)}{esc(beat["time"])}'
        else:
            frame = ""
            timing = ""
            if index < len(beats):
                rows.append(("video", "Script", esc(beats[index])))
        if shot:
            rows.append(("video", "Shot", f'{esc(shot["camera"])}. <span class="wl-muted">Show:</span> '
                                          f'{esc(shot["show"])} <span class="wl-len">{esc(shot["length"])}</span>'))
        elif index < len(shots):
            rows.append(("video", "Shot", esc(shots[index])))
        listed = "".join(f'<div><dt>{icon(symbol, 14)}{name}</dt><dd>{text}</dd></div>'
                         for symbol, name, text in rows)
        cards.append(f'<div class="wl-beat"><div class="wl-beat__top"><span class="wl-beat__n">{index + 1}</span>'
                     f'<span class="wl-beat__time">{timing}</span></div>{frame}'
                     f'<dl class="wl-beat__rows">{listed}</dl></div>')
    return f'<div class="wl-board">{"".join(cards)}</div>'


# ---------- page frame ----------

def top_bar():
    return (f'<div class="wl-topbar"><img class="wl-logo" src="{IMAGES}logo.png" alt="Wushiland Boba" '
            f'width="34" height="40"><div class="wl-topbar__name"><strong>Wushiland Boba</strong>'
            f'<span>Video brief studio</span></div>'
            f'<span class="wl-chip wl-chip--quiet wl-topbar__note">{icon("lock", 14)}Staff only · '
            f'nothing is posted automatically</span></div>')


def hero(result, approved, has_key):
    kicker = "Weekly plan"
    if result:
        count = len(result["briefs"])
        kicker = f"Weekly plan · {date.fromisoformat(result['start']).year}"
        title = (f'Video briefs for <span class="wl-grad">'
                 f'{esc(week_label(result["start"], result["end"], year=False))}</span>')
        lede = (f"{count} short-video draft{'s' if count != 1 else ''} ready for staff review"
                + (f", {approved} approved for headquarters." if approved else ". None approved yet."))
        weather = result["weather"]
        mode = {"LLM-assisted": ("spark", "Drafted by the AI agent", ""),
                "Mixed": ("alert", "Some drafts are templates", "warn"),
                "Templates": ("alert", "Template fallback", "warn")}.get(result["mode"], ("info", result["mode"], ""))
        chips = [chip(f'{icon("thermo", 14)}{esc(weather.get("label", "Simulated"))} weather · '
                      f'{esc(weather["condition"])}, {esc(weather["fahrenheit"])}°F'),
                 chip(f'{icon("people", 14)}{esc(weather["audience"])}'),
                 chip(f'{icon(mode[0], 14)}{esc(mode[1])}', mode[2])]
    else:
        title = 'Plan your first <span class="wl-grad">week of videos</span>'
        lede = "Choose a week below. The agent drafts up to five short videos for staff to review and film."
        chips = []
    if not has_key:
        chips.append(chip(f'{icon("alert", 14)}No model key, so plans will be templates', "warn"))
    return (f'<section class="wl-hero"><div class="wl-hero__copy"><span class="wl-kicker">{esc(kicker)}</span>'
            f'<h1 class="wl-display">{title}</h1><p class="wl-lede">{esc(lede)}</p>'
            f'<div class="wl-chips">{"".join(chips)}</div></div>'
            f'<div class="wl-hero__art"><img src="{IMAGES}hero-matcha-trio.webp" alt="Three Wushiland Boba '
            f'matcha drinks with a whisk and matcha powder" width="1100" height="683" fetchpriority="high" '
            f'decoding="async"></div></section>')


def meter(share):
    share = max(0.0, min(1.0, share))
    return f'<div class="wl-meter" aria-hidden="true"><span style="width:{share * 100:.0f}%"></span></div>'


def kpis(result, approved, age, spent, cap, spend_error, now):
    """Four headline numbers. Each tile is (label, value, meter HTML, note HTML)."""
    tiles = []
    total = len(result["briefs"]) if result else 0
    tiles.append(("Approved for headquarters", f"{approved} of {total}" if result else "None",
                  meter(approved / total) if total else "",
                  esc("Staff send the approved file. The app never sends it." if result else "No plan yet")))
    upcoming = sorted(moment for moment in (datetime.fromisoformat(brief["posting_time"])
                                            for brief in (result or {}).get("briefs", [])) if moment >= now)
    if upcoming:
        tiles.append(("Next suggested post", f"{upcoming[0]:%a} {clock(upcoming[0])}", "",
                      esc(f"{upcoming[0]:%B} {upcoming[0].day}, Eastern time")))
    else:
        tiles.append(("Next suggested post", "None", "", esc("No more posting times in this plan")))
    if age is None:
        tiles.append(("Trend data", "None", "", status("warn", "No trend data")))
    else:
        freshness = status("good", "Current") if age <= 7 else status("warn", "Out of date")
        tiles.append(("Trend data", f"{age} day{'s' if age != 1 else ''} old", "", freshness))
    if spend_error:
        tiles.append(("Model spend this month", "Unavailable", "", status("bad", spend_error[:120])))
    else:
        tiles.append(("Model spend this month", f"${spent:,.2f}", meter(spent / cap) if cap else "",
                      esc(f"of the ${cap:,.0f} monthly cap")))
    return '<div class="wl-kpis">' + "".join(
        f'<div class="wl-kpi"><div class="wl-kpi__label">{esc(label)}</div><div class="wl-kpi__value">'
        f'{esc(value)}</div>{bar}<div class="wl-kpi__note">{note}</div></div>'
        for label, value, bar, note in tiles) + "</div>"


def footer():
    return ('<footer class="wl-footer"><span>Drafts for staff review. Nothing is posted or sent '
            'automatically.</span><span>Photos: Wushiland Boba Matcha Series and menu screens.</span></footer>')


# ---------- plan ----------

EVENT_KINDS = {"tie_in": ("star", "Event to tie in"), "break": ("pause", "Campus break, audience changes"),
               "avoid": ("ban", "No posting")}


def schedule(result, categories, today):
    """The planning week as a calendar: events as bars, suggested posts in each day."""
    start, end = date.fromisoformat(result["start"]), date.fromisoformat(result["end"])
    days = [start + timedelta(days=offset) for offset in range((end - start).days + 1)]
    blocked = blocked_dates(result["events"])
    posts = {}
    for number, brief in enumerate(result["briefs"], 1):
        moment = datetime.fromisoformat(brief["posting_time"])
        posts.setdefault(moment.date(), []).append((moment, number, brief))
    cells = []
    for column, day in enumerate(days, 1):
        state = " is-today" if day == today else " is-past" if day < today else ""
        mark = "<em>Today</em>" if day == today else ""
        cells.append(f'<div class="wl-dh{state}" style="grid-column:{column};grid-row:1">'
                     f'<span>{day:%a}</span><b>{day.day}</b>{mark}</div>')
    row = 2
    kinds_seen = []
    for event in result["events"]:
        first = max(start, date.fromisoformat(event["start"]))
        last = min(end, date.fromisoformat(event["end"]))
        if first > last:
            continue
        kind = "avoid" if event["name"] in HOLIDAYS or event.get("kind") == "avoid" else event.get("kind", "tie_in")
        kind = kind if kind in EVENT_KINDS else "tie_in"
        kinds_seen.append(kind)
        symbol, meaning = EVENT_KINDS[kind]
        spans = f'{event["start"]} to {event["end"]}' if event["start"] != event["end"] else event["start"]
        cells.append(f'<div class="wl-evbar wl-evbar--{kind}" style="grid-column:{(first - start).days + 1} / '
                     f'span {(last - first).days + 1};grid-row:{row}" title="{esc(meaning)}: {esc(event["name"])}, '
                     f'{esc(spans)}">{icon(symbol, 13)}<span>{esc(event["name"])}</span></div>')
        row += 1
    for column, day in enumerate(days, 1):
        items = sorted(posts.get(day, []), key=lambda item: (item[0], item[1]))
        content = "".join(
            f'<div class="wl-post">{cup(categories.get(brief["product"]), "xs")}<div><b>{clock(moment)}</b>'
            f'<span>#{number} {esc(brief["product"])}</span></div></div>' for moment, number, brief in items)
        if day in blocked:
            content += f'<div class="wl-dcell__note">{icon("ban", 13)}No posting</div>'
        elif not items:
            content = '<div class="wl-dcell__empty">Open</div>'
        state = " is-blocked" if day in blocked else " is-past" if day < today else ""
        cells.append(f'<div class="wl-dcell{state}" style="grid-column:{column};grid-row:{row}">{content}</div>')
    legend = "".join(f'<span class="wl-legend wl-legend--{kind}">{icon(EVENT_KINDS[kind][0], 13)}'
                     f'{EVENT_KINDS[kind][1]}</span>' for kind in dict.fromkeys(kinds_seen))
    note = ('<span class="wl-legend wl-legend--note">The calendar lists university dates, Steelers home '
            'games and holidays only.</span>')
    return (f'<div class="wl-sched"><div class="wl-sched__scroll"><div class="wl-sched__grid">{"".join(cells)}'
            f'</div></div><div class="wl-sched__legend">{legend}{note}</div></div>')


def brief_card(number, brief, category, approved):
    name = FORMAT_NAMES.get(brief["format"], str(brief["format"]).title())
    chips = [chip(f'{icon("clock", 14)}{esc(posting_label(brief["posting_time"]))} ET', "time")]
    if "brand_score" in brief:
        chips.append(chip(f'{icon("star", 14)}Brand fit {esc(brief["brand_score"])}/5', "score"))
    else:
        chips.append(chip("Not brand scored", "muted"))
    if brief.get("trend_candidate_id"):
        chips.append(chip(f'{icon("trend", 14)}Adapts a reviewed topic', "trend"))
    if approved:
        chips.append(status("good", "Approved"))
    return (f'<article class="wl-brief"><div class="wl-brief__head">{cup(category, "lg", lazy=number > 2)}'
            f'<div class="wl-brief__meta"><div class="wl-brief__kicker"><span class="wl-num">{number:02d}</span>'
            f'{esc(name)} video · {esc(category or "Menu drink")}</div>'
            f'<h3 class="wl-brief__title">{esc(brief["product"])}</h3><div class="wl-chips">{"".join(chips)}</div>'
            f'</div></div><blockquote class="wl-hook">{esc(brief["hook"])}</blockquote>'
            f'<p class="wl-concept">{esc(brief["concept"])}</p>{storyboard(brief)}'
            f'<p class="wl-brief__foot">{icon("alert", 14)}{esc(brief["staff_review"])}</p></article>')


def reasons_label(brief):
    links = sum(str(source).startswith("https://") for source in dict.fromkeys(brief["sources"]))
    count = len(brief["rationale"])
    return f"Why this idea: {count} reason{'s' if count != 1 else ''}" + (
        f", {links} source link{'s' if links != 1 else ''}" if links else "")


def reasons(brief):
    items = "".join(f"<li>{esc(line)}</li>" for line in brief["rationale"])
    others = [source for source in dict.fromkeys(brief["sources"]) if not str(source).startswith("https://")]
    named = "".join(f"<li>{esc(source)}</li>" for source in others)
    return (f'<ul class="wl-reasons">{items}</ul>'
            + (f'<p class="wl-sub">Sources</p><ul class="wl-sources">{named}</ul>' if named else ""))


# ---------- trends ----------

def decision(value):
    kind, symbol, label = DECISIONS.get(value, ("neutral", "info", str(value).title()))
    return status(kind, label, symbol)


def trend_intro(reviews):
    counts = {name: sum(review.get("decision") == name for review in reviews) for name in DECISIONS}
    summary = "".join(f'<span class="wl-count">{decision(name)}<b>{counts[name]}</b></span>' for name in DECISIONS)
    return (f'<div class="wl-callout">{icon("info", 18)}<div><strong>A small search sample, not a trending '
            f'chart.</strong> A trend can be adopted only after staff record the same format in three of its '
            f'videos, then plan the week again. <span class="wl-muted">Adapt: may be used in briefs. Watch: '
            f'not adopted yet. Reject: not suitable.</span></div></div>'
            + (f'<div class="wl-counts">{summary}</div>' if reviews else ""))


def topic_card(number, item, categories):
    level = {"multi_creator_sample": "Several creators", "candidate_inspiration": "Inspiration only"}.get(
        item.get("evidence_level"), "")
    chips = [chip(f'{icon("video", 14)}{len(item.get("evidence", []))} video'
                  f'{"s" if len(item.get("evidence", [])) != 1 else ""}')]
    if level:
        chips.append(chip(f'{icon("people", 14)}{esc(level)}'))
    idea = ""
    draft = item.get("creative_draft")
    if draft and item.get("product"):
        shots = "".join(f"<li>{esc(line)}</li>" for line in draft.get("shots", []))
        idea = (f'<div class="wl-idea">{cup(categories.get(item["product"]), "sm")}<div>'
                f'<span class="wl-kicker">Closest menu drink · idea not reviewed</span>'
                f'<h4>{esc(item["product"])}</h4><p>{esc(item.get("adaptation_concept") or draft["hook"])}</p>'
                f'<p class="wl-idea__hook">Hook: “{esc(draft["hook"])}”</p><ul>{shots}</ul></div></div>')
    blockers = item.get("blockers") or []
    missing = ("".join(f"<li>{esc(line)}</li>" for line in blockers))
    return (f'<div class="wl-topic"><div class="wl-topic__head"><div><span class="wl-kicker">Topic {number}</span>'
            f'<h3>{esc(item["label"])}</h3></div>{decision(item["decision"])}</div>'
            f'<div class="wl-chips">{"".join(chips)}</div><p class="wl-topic__reason">{esc(item["reason"])}</p>'
            f'{idea}' + (f'<details class="wl-details"><summary>{icon("alert", 14)}What still needs checking '
                         f'({len(blockers)})</summary><ul>{missing}</ul></details>' if blockers else "") + '</div>')


def video_head(index, video, review):
    seen = status("good", f"Reviewed as {review.get('format')}") if review else status("neutral", "Not reviewed yet",
                                                                                          "eye")
    return (f'<div class="wl-video__head"><span class="wl-platform wl-platform--{slug(platform(video["source_url"]))}">'
            f'{esc(platform(video["source_url"]))}</span><b>Video {index + 1}</b>'
            f'<span class="wl-muted">Posted {esc(str(video.get("published_at", ""))[:10])}</span></div>'
            f'<div class="wl-video__meta">{seen}<span class="wl-muted">{esc(counts(video))}</span></div>')


# ---------- menu ----------

def menu_banner(total):
    return (f'<section class="wl-banner"><div class="wl-banner__copy"><span class="wl-kicker">The menu</span>'
            f'<h2 class="wl-display wl-display--md">Every drink the agent <span class="wl-grad">may feature</span>'
            f'</h2><p>{total} drinks typed from the menu screens the shop shared on November 27, 2026. A crown marks '
            f'the menu\'s popular drinks. Prices and calories are not stored, so briefs never mention them.</p>'
            f'</div><div class="wl-banner__art"><img src="{IMAGES}matcha-lineup.webp" alt="Wushiland Boba Matcha '
            f'Series drinks" width="1100" height="644" loading="lazy" decoding="async"></div></section>')


def menu_grid(products, chosen, popular_only, planned, recent, cold):
    groups = {}
    for product in products:
        groups.setdefault(product["category"], []).append(product)
    order = [name for name in CATEGORY_ORDER if name in groups] + sorted(set(groups) - set(CATEGORY_ORDER))
    cards = []
    for category in order:
        if chosen and chosen != "All" and category != chosen:
            continue
        drinks = [item for item in groups[category] if item.get("popular") or not popular_only]
        if not drinks:
            continue
        resting = cold and category == "Ice Cream Drinks"
        shots = {item.get("shot") for item in groups[category]}
        rows = []
        for item in drinks:
            tags = []
            if item["name"] in planned:
                tags.append(chip(f'{icon("calendar", 13)}In this plan', "plan"))
            if item["name"] in recent:
                tags.append(chip(f'{icon("clock", 13)}Planned recently', "muted"))
            if item.get("hot"):
                tags.append(chip(f'{icon("thermo", 13)}Can be hot', "warn"))
            # An empty crown slot keeps every drink name in line.
            crown = '<span class="wl-crown"></span>'
            if item.get("popular"):
                crown = (f'<span class="wl-crown" title="Popular on the menu">{icon("crown", 15)}</span>'
                         '<span class="wl-sr">Popular: </span>')
            shot = ""
            if len(shots) > 1 and item.get("shot"):
                shot = f'<p class="wl-drink__shot">{icon("video", 13)}{esc(item["shot"])}</p>'
            planned_class = " is-planned" if item["name"] in planned else ""
            rows.append(f'<li class="wl-drink{planned_class}"><div class="wl-drink__name">{crown}'
                        f'<span>{esc(item["name"])}</span></div>'
                        f'<div class="wl-drink__tags">{"".join(tags)}</div>{shot}</li>')
        shared_shot = ""
        if len(shots) == 1 and next(iter(shots)):
            shared_shot = f'<p>{icon("video", 13)}{esc(next(iter(shots)))}</p>'
        note = (f'<p class="wl-cat__note">{icon("thermo", 13)}Left out of cold weeks (below 50°F), '
                f'including this one.</p>' if resting else "")
        plural = "s" if len(drinks) != 1 else ""
        resting_class = " is-resting" if resting else ""
        cards.append(f'<article class="wl-cat{resting_class}"><header class="wl-cat__board">'
                     f'<div><h3>{esc(category)}</h3><span>{len(drinks)} drink{plural}</span>{shared_shot}'
                     f'</div>{cup(category, "board")}</header>{note}<ul class="wl-cat__list">{"".join(rows)}</ul>'
                     f'</article>')
    if not cards:
        return empty_state("No drinks match", "Choose another category or switch off Popular only.")
    return f'<div class="wl-menu">{"".join(cards)}</div>'


def ordering(options):
    sweet = "".join(f'<li><span></span>{esc(level)}%</li>' for level in options.get("sweetness_percent", []))
    ice = "".join(chip(esc(choice)) for choice in options.get("ice", []))
    shots = "".join(chip(esc(choice)) for choice in options.get("tea_shot_for_milk_tea_and_latte", []))
    extras = "".join(f"<li>{esc(line)}</li>" for line in options.get("extras", []))
    toppings = "".join(chip(esc(name), "topping") for name in options.get("toppings", []))
    prep = options.get("preparation", {})
    steps = "".join(f'<li><span>{number}</span>{esc(step[:1].upper() + step[1:])}</li>'
                    for number, step in enumerate(prep.get("usual_order", []), 1))
    heading = section("Choices staff can explain on camera", "How ordering works", options.get("note", ""))
    return (f'<section class="wl-order">{heading}'
            f'<div class="wl-order__grid"><div class="wl-opt"><h4>Sweetness</h4><ol class="wl-sweet">{sweet}</ol>'
            f'</div><div class="wl-opt"><h4>Ice</h4><div class="wl-chips">{ice}</div></div>'
            f'<div class="wl-opt"><h4>Tea shot</h4><p class="wl-sub">Milk teas and lattes</p>'
            f'<div class="wl-chips">{shots}</div></div><div class="wl-opt"><h4>Extras</h4><ul>{extras}</ul></div>'
            f'</div><div class="wl-opt wl-opt--wide"><h4>Toppings</h4><div class="wl-chips">{toppings}</div></div>'
            + (f'<div class="wl-prep"><div><span class="wl-kicker">How a drink is made</span><h3>The usual order '
               f'behind the counter</h3><p>{esc(prep.get("sealing", ""))} {esc(prep.get("differences", ""))}</p>'
               f'<p class="wl-sub">{esc(prep.get("source", ""))}</p></div><ol class="wl-steps">{steps}</ol></div>'
               if steps else "") + "</section>")


# ---------- alerts, chat and how it works ----------

def alerts_status(last, count):
    if not last:
        return ""
    # While warming up, the warning below the strip says so in full.
    warming = "" if last.get("warming_up") else status("good", "Active")
    return (f'<div class="wl-strip">{icon("calendar", 16)}<span>Last check <b>{esc(last.get("date"))}</b></span>'
            f'<span>Qualifying topics <b>{esc(last.get("qualifying", 0))}</b></span>'
            f'<span>Alerts saved <b>{count}</b></span>{warming}</div>')


def alert_card(alert):
    return (f'<div class="wl-alert"><div class="wl-alert__date">{icon("calendar", 14)}{esc(alert.get("date"))}</div>'
            f'<h3>{esc(alert.get("label"))}</h3><p>{esc(alert.get("reason"))}</p>'
            f'<div class="wl-alert__idea"><span class="wl-kicker">Idea, not reviewed</span>'
            f'<p>{esc(alert.get("idea"))}</p></div></div>')


def chat_intro(result, left, limit):
    week = week_label(result["start"], result["end"])
    examples = ("Why is brief 2 posted on that day?", "Which drinks did the agent avoid this week, and why?",
                "Is anything blocked for posting this week?")
    listed = "".join(f"<li>{esc(text)}</li>" for text in examples)
    return (f'<div class="wl-chatintro"><img src="{IMAGES}logo.png" alt="" width="44" height="52"><div>'
            f'<h3>Ask about the plan for {esc(week)}</h3><p>The assistant reads the saved plan, calendar, menu '
            f'and trend reviews. It cannot post, collect data or approve anything. {left} of {limit} questions '
            f'left today.</p><ul>{listed}</ul></div></div>')


PIPELINE = (
    ("Collect", "A small sample of public TikTok and Instagram videos is saved on a schedule."),
    ("Review topics", "Code filters the videos and adds blockers. A model marks each topic adapt, watch or reject."),
    ("Draft", "The agent chooses its own tools, reads the calendar, weather and menu, and drafts briefs."),
    ("Check", "Code checks every draft against the menu, the calendar and the content rules, and a second "
              "model call scores brand fit."),
    ("Approve", "Staff edit and approve. The approved file goes to headquarters by hand."),
)


def pipeline():
    steps = "".join(f'<li><span>{number}</span><h4>{esc(name)}</h4><p>{esc(text)}</p></li>'
                    for number, (name, text) in enumerate(PIPELINE, 1))
    return (f'{section("From public videos to approved briefs", "How it works", "One planning agent inside a fixed workflow, with a person approving the result.")}'
            f'<ol class="wl-pipeline">{steps}</ol>')


def trace(steps):
    if not steps:
        return empty_state("No steps yet", "Plan a week to see every step the application and the agent took.",
                           "bolt")
    rows = []
    for step in steps:
        text = str(step)
        if text.startswith("Agent tool"):
            kind, symbol = "tool", "bolt"
        elif re.match(r"(Rejected|Withheld|Downgraded|Skipped|Switched|Agent stopped|Brand scoring unavailable)",
                      text):
            kind, symbol = "warn", "alert"
        elif text.startswith(("Approved", "Model round", "Trend review", "Kept")):
            kind, symbol = "good", "check"
        else:
            kind, symbol = "plain", "dot"
        rows.append(f'<li class="wl-trace--{kind}">{icon(symbol, 14)}<span>{esc(text)}</span></li>')
    tools = sum(str(step).startswith("Agent tool") for step in steps)
    note = (f"{len(steps)} step{'s' if len(steps) != 1 else ''}, "
            f"{tools} agent tool call{'s' if tools != 1 else ''}.")
    return (f'{section("Every step for this plan", "Run log", note)}'
            f'<ol class="wl-trace">{"".join(rows)}</ol>')


# ---------- sign in ----------

def signin_art():
    return (f'<div class="wl-signin-art"><img src="{IMAGES}signin-matcha.webp" alt="Matcha Latte and Green Tea '
            f'Latte Matcha Foam from Wushiland Boba" width="760" height="929" fetchpriority="high" '
            f'decoding="async"></div>')


def signin_heading():
    return (f'<div class="wl-signin"><img class="wl-logo" src="{IMAGES}logo.png" alt="Wushiland Boba" width="56" '
            f'height="65"><span class="wl-kicker">Staff studio</span><h1 class="wl-display">Weekly '
            f'<span class="wl-grad">video briefs</span></h1><p class="wl-lede">Plan, review and approve short '
            f'videos for the shop. The agent drafts and staff decide. Nothing is posted automatically.</p></div>')


def signin_note():
    return (f'<p class="wl-fine">{icon("lock", 14)}Ask the team for the password. After five wrong tries '
            f'this tab stops accepting it.</p>')


def locked():
    return empty_state("The page is locked", "An administrator needs to set the staff password.", "lock")
