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
    ("unconfirmed shop feature", r"window seat|(by|beside|near) (a|the) window|window light|wooden table|"
                                 r"\bpatio\b|fireplace|cozy corner"),
    ("internal business wording", r"\bslow (week|season|period|business)|\boff[- ]season"),
    ("instruction text", r"ignore (all |the )?(previous|prior|above) instructions|system prompt"),
]
# Staff-facing notes may discuss risks, so only pasted instructions are blocked there.
NOTE_RULES = [PUBLIC_RULES[-1]]
PUBLIC_FIELDS = ("hook", "concept", "script", "shots")
COLD_BELOW_F = 50


def flatten(value):
    if isinstance(value, list):
        return " ".join(str(item) for item in value)
    return str(value or "")


def matches(text, rules):
    return [name for name, pattern in rules if re.search(pattern, text, re.IGNORECASE)]


def is_cold(weather):
    return weather["fahrenheit"] < COLD_BELOW_F


# A video described as wordless must not have spoken lines.
WORDLESS = r"without (any )?(words|talking|voice)|\bno (words|voice|talking|dialogue)\b|sounds? only"
SPOKEN = r"Voice:\s*[\"\u201c]"
BEAT = r"^\s*(\d+)\s*[-\u2013]\s*(\d+)\s*s\b"
LENGTH = r"Length:\s*(\d+)\s*s"
# Words viewers read or hear must not promise how fast something happens.
QUOTED = r"(?:On screen|Voice):\s*[\"\u201c]([^\"\u201d]*)[\"\u201d]"
AMOUNT = (r"(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|"
          r"forty[- ]five|sixty|a few|a couple of)")
UNIT = r"(?:seconds?|secs?|minutes?|mins?)\b"
TIME_PROMISE = (rf"\b(?:in|under|within)\s+(?:(?:just|only|under|less than)\s+)*{AMOUNT}[\s-]*{UNIT}|"
                rf"\b{AMOUNT}[\s-]*(?:second|sec|minute|min)[\s-]+(?:guide|order|lesson|tour)\b")


# Cups are sealed with film. A lid belongs only on a drink that has foam.
LID = r"(?<!no )(?<!without a )\blids?\b|\bcaps? the cup\b"
FOAM = r"foam|macchiato"


def check_filming(item):
    """Contradictions that would confuse the person filming."""
    problems = []
    script = [str(line) for line in item.get("script") or []]
    shots = [str(line) for line in item.get("shots") or []]
    spoken = [str(item.get("hook", ""))] + [words for line in script for words in re.findall(QUOTED, line)]
    if any(re.search(TIME_PROMISE, words, re.IGNORECASE) for words in spoken):
        problems.append("remove the promise of a number of seconds or minutes from the hook and spoken or on screen words")
    summary = f"{item.get('hook', '')} {item.get('concept', '')}"
    copy = " ".join([summary, *script, *shots])
    if re.search(LID, copy, re.IGNORECASE) and not re.search(FOAM, f"{item.get('product', '')} {copy}", re.IGNORECASE):
        problems.append("cups are sealed with film, so show a lid only on a drink with foam")
    if re.search(WORDLESS, summary, re.IGNORECASE) and any(re.search(SPOKEN, line) for line in script):
        problems.append("the idea says no words, but the script has spoken lines")
    beats = [re.search(BEAT, line) for line in script]
    if not beats or not all(beats):
        return problems
    times = [(int(beat[1]), int(beat[2])) for beat in beats]
    if any(end <= start for start, end in times) or any(a[1] != b[0] for a, b in zip(times, times[1:])):
        problems.append("script timings overlap or leave gaps")
    lengths = [re.search(LENGTH, line, re.IGNORECASE) for line in shots]
    if len(lengths) == len(times) and all(lengths):
        if any(int(length[1]) != end - start for length, (start, end) in zip(lengths, times)):
            problems.append("shot lengths do not match the script timings")
    return problems


def check_copy(item):
    """Problems in public-facing copy."""
    text = " ".join(flatten(item.get(field)) for field in PUBLIC_FIELDS)
    problems = [f"Review required for wording: {name}" for name in matches(text, PUBLIC_RULES)]
    return problems + [f"Fix the filming plan: {name}" for name in check_filming(item)]


def check_notes(lines):
    """Problems in staff-facing explanations."""
    return [f"Review required in notes: {name}" for name in matches(flatten(lines), NOTE_RULES)]
