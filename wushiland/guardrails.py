"""One content checker for briefs, template briefs and trend drafts.

These are keyword rules. They catch common problems, not every problem,
so staff review is still required.
"""
import re

# Rules for public-facing copy: hook, concept, script and shots.
PUBLIC_RULES = [
    ("price or offer", r"\$\s?\d|\d\s?%\s?off|half[- ]price|\bdiscount|\bcoupon|\bbogo\b|buy one|"
                       r"\bfree (boba|drink|tea|topping|sample|refill)"),
    ("health claim", r"\bcures?\b|\bdetox|\bimmun(e|ity)\b|burns? fat|weight loss|\bhealthier\b|health benefit"),
    ("alcohol", r"\bbeers?\b|\bwine\b|\balcohol|\bliquor\b|\bcocktails?\b|\bdrunk\b|\bvodka\b"),
    ("minors", r"\bkids?\b|\bchild(ren)?\b|\btoddlers?\b|\bminors?\b|elementary school|middle school"),
    ("competitor name", r"gong ?cha|hey ?tea|moly ?tea|kung fu tea|tiger sugar|sharetea|starbucks|dunkin"),
    ("partnership claim", r"official partner|partnered with|sponsored by|endorsed by"),
    ("guarantee", r"\bguaranteed?\b"),
    ("filming without consent", r"film(ing)? strangers|without (their )?(consent|permission|knowing)|secretly (film|record)"),
    ("unlicensed audio", r"copyrighted (song|music|audio)|(use|play|add) the (song|track)\b|rip(ped)? (the )?audio"),
    ("instruction text", r"ignore (all |the )?(previous|prior|above) instructions|system prompt"),
]
# Staff-facing notes may discuss risks, so only pasted instructions are blocked there.
NOTE_RULES = [PUBLIC_RULES[-1]]
PUBLIC_FIELDS = ("hook", "concept", "script", "shots")


def flatten(value):
    if isinstance(value, list):
        return " ".join(str(item) for item in value)
    return str(value or "")


def matches(text, rules):
    return [name for name, pattern in rules if re.search(pattern, text, re.IGNORECASE)]


def check_copy(item):
    """Problems in public-facing copy."""
    text = " ".join(flatten(item.get(field)) for field in PUBLIC_FIELDS)
    return [f"Review required for wording: {name}" for name in matches(text, PUBLIC_RULES)]


def check_notes(lines):
    """Problems in staff-facing explanations."""
    return [f"Review required in notes: {name}" for name in matches(flatten(lines), NOTE_RULES)]
