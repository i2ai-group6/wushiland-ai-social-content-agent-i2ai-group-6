"""The short Monday email: formatted for reading, with a plain text copy.

The full report, with reasons, scores and sources, stays in the saved files and the app.
"""
from datetime import date, datetime
from html import escape

from .language import counts, label
from .trend_review import drink_idea

APP_URL = "https://wushiland-boba-briefs.streamlit.app"
NOT_POSTED = "Drafts for staff review. Nothing has been posted."
SAMPLE = "A small search sample, not a trending chart. Watch a video before using its idea."
MORE = "To approve a draft or see why it was chosen, open the app"
MAX_TOPICS = 5


def day(value):
    value = date.fromisoformat(value)
    return f"{value:%b} {value.day}"


def when(brief):
    posting = datetime.fromisoformat(brief["posting_time"])
    return f"{posting:%a %b} {posting.day}, {posting:%I:%M %p} ET".replace(", 0", ", ")


def schedule(briefs):
    """Briefs in posting order, each with the number used below and in the app."""
    return sorted(enumerate(briefs, 1), key=lambda item: datetime.fromisoformat(item[1]["posting_time"]))


def title(result):
    return f"Weekly video briefs: {day(result['start'])} to {day(result['end'])}"


def warnings(result, notes):
    """Things staff must see before they use anything below."""
    found = []
    if result["mode"] == "Templates":
        found.append("TEMPLATE FALLBACK. The AI agent did not produce these briefs.")
    elif result["mode"] == "Mixed":
        found.append("Some briefs below are templates, not AI drafts.")
    return found + [f"Data warning: {note}" for note in notes]


def context(result):
    weather = result["weather"]
    updated = result.get("trend_evidence", {}).get("snapshot_at")
    return (f"Weather ({weather.get('label', 'SIMULATED')}): {weather['condition']}, {weather['fahrenheit']}F. "
            f"Video data updated: {day(updated[:10]) if updated else 'none'}.")


def topics(result):
    """Topics worth a look, each with its warning and video links."""
    found = []
    for review in result.get("trend_reviews", []):
        if review["decision"] == "reject":
            continue
        status = "reviewed by staff" if review["decision"] == "adapt" else "not yet reviewed"
        # The saved videos are already in display order.
        links = [(video["source_url"], f"{counts(video)} {label(video)}", video.get("translation", ""))
                 for video in review.get("evidence", [])[:3]]
        found.append((f"{review['label']} ({status})", drink_idea(review), review.get("language_note", ""), links))
    return found[:MAX_TOPICS]


def spend(spent, cap):
    return f"Model spend this month (estimate): ${spent:.2f} of ${cap:.2f}."


def weekly_email(result, spent, cap, notes=()):
    """Return the plain text and HTML versions. The first text line is the subject."""
    return plain(result, spent, cap, notes), formatted(result, spent, cap, notes)


def plain(result, spent, cap, notes):
    briefs = result["briefs"]
    lines = [title(result), "", NOT_POSTED, context(result)]
    lines += [f"** {warning}" for warning in warnings(result, notes)]
    if not briefs:
        lines += ["", "No eligible posting date remains in this week."]
    else:
        lines += ["", "THIS WEEK"]
        lines += [f"{when(b)}: {number}. {b['product']}. {b['hook']}" for number, b in schedule(briefs)]
    for number, brief in enumerate(briefs, 1):
        lines += ["", "", f"{number}. {brief['hook']}", f"{brief['product']}. Post {when(brief)}.", "",
                  brief["concept"]]
        for name in ("script", "shots"):
            lines += ["", name.upper()]
            lines += [f"  {step}. {line}" for step, line in enumerate(brief[name], 1)]
    for check in dict.fromkeys(brief["staff_review"] for brief in briefs):
        lines += ["", check]
    if topics(result):
        lines += ["", "", "TOPICS TO CHECK", SAMPLE]
        for name, idea, note, links in topics(result):
            lines += ["", name] + [text for text in (idea, note) if text]
            for url, about, translation in links:
                lines += [f"- {url}" + (f" ({about})" if about else "")]
                if translation:
                    lines += [f"  Caption translated by AI: {translation}"]
    lines += ["", "", f"{MORE}: {APP_URL}", spend(spent, cap)]
    return "\n".join(lines) + "\n"


def paragraph(text, style=""):
    return f'<p style="margin:8px 0;{style}">{escape(str(text))}</p>'


def link(url, text):
    # Only web addresses become links.
    if not url.startswith("https://"):
        return escape(url)
    return f'<a href="{escape(url)}">{escape(text)}</a>'


def formatted(result, spent, cap, notes):
    briefs = result["briefs"]
    small = "color:#666666;font-size:13px;"
    heading = "font-size:17px;margin:28px 0 8px;border-top:1px solid #dddddd;padding-top:18px;"
    parts = ['<div style="font-family:Arial,sans-serif;font-size:15px;line-height:1.5;color:#222222;'
             'max-width:640px;">',
             f'<h1 style="font-size:21px;margin:0 0 8px;">{escape(title(result))}</h1>',
             paragraph(NOT_POSTED), paragraph(context(result), small)]
    parts += [paragraph(warning, "background:#fff3cd;padding:10px;font-weight:bold;")
              for warning in warnings(result, notes)]
    if not briefs:
        parts.append(paragraph("No eligible posting date remains in this week."))
    else:
        cell = 'style="border:1px solid #dddddd;padding:6px 8px;text-align:left;vertical-align:top;"'
        rows = [f"<tr><th {cell}>When</th><th {cell}>Drink</th><th {cell}>Hook</th></tr>"]
        for number, brief in schedule(briefs):
            rows.append(f"<tr><td {cell}>{escape(when(brief))}</td><td {cell}>{escape(brief['product'])}</td>"
                        f"<td {cell}>{number}. {escape(brief['hook'])}</td></tr>")
        parts.append('<table style="border-collapse:collapse;width:100%;font-size:14px;margin-top:12px;">'
                     + "".join(rows) + "</table>")
    for number, brief in enumerate(briefs, 1):
        parts += [f'<h2 style="{heading}">{number}. {escape(brief["hook"])}</h2>',
                  paragraph(f"{brief['product']}. Post {when(brief)}.", small), paragraph(brief["concept"])]
        for name in ("script", "shots"):
            items = "".join(f'<li style="margin-bottom:6px;">{escape(line)}</li>' for line in brief[name])
            parts.append(f'<p style="margin:12px 0 4px;"><b>{name.title()}</b></p>'
                         f'<ol style="margin:0;padding-left:22px;">{items}</ol>')
    parts += [paragraph(check, "font-style:italic;margin-top:20px;")
              for check in dict.fromkeys(brief["staff_review"] for brief in briefs)]
    if topics(result):
        parts += [f'<h2 style="{heading}">Topics to check</h2>', paragraph(SAMPLE, small)]
        for name, idea, note, links in topics(result):
            parts.append(f'<p style="margin:16px 0 4px;"><b>{escape(name)}</b></p>')
            if idea:
                parts.append(paragraph(idea))
            if note:
                parts.append(paragraph(note, small))
            items = []
            for index, (url, about, translation) in enumerate(links, 1):
                extra = f" {escape(about)}" if about else ""
                if translation:
                    extra += f"<br>Caption translated by AI: {escape(translation)}"
                items.append(f"<li>{link(url, f'Watch video {index}')}.{extra}</li>")
            parts.append(f'<ul style="margin:0;padding-left:22px;">{"".join(items)}</ul>')
    parts += [f'<p style="{heading}">{escape(MORE)}: {link(APP_URL, APP_URL)}</p>',
              paragraph(spend(spent, cap), small), "</div>"]
    return "\n".join(parts)
