"""Load the skill folder that guides the planning agent."""
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "skills" / "wushiland-brief"
FILES = ("SKILL.md", "brand_voice.md", "safety_rules.md", "brief_template.md")


def load_skill():
    """Return the skill text. A missing file is an error, so the agent never runs unguided."""
    parts = []
    for name in FILES:
        parts.append((SKILL / name).read_text(encoding="utf-8").strip())
    return "\n\n".join(parts)
