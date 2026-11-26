"""Track model spending and refuse calls that would pass the monthly cap."""
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

# US dollars per 1 million tokens: (input, output). Prompts under 100,000 tokens.
# Check the provider's price page before relying on these.
PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
# Unknown models are charged at a high rate, so the cap errs on the safe side.
UNKNOWN_PRICE = (10.00, 50.00)
DEFAULT_MONTHLY_CAP = 50.00
LOCK = threading.Lock()


class BudgetError(ValueError):
    """The spending limit does not allow another model call."""


def ledger_path():
    default = Path(__file__).resolve().parent.parent / "runtime" / "spend.json"
    return Path(os.getenv("WUSHILAND_LEDGER", str(default)))


def monthly_cap():
    text = os.getenv("WUSHILAND_MONTHLY_CAP_USD", str(DEFAULT_MONTHLY_CAP))
    try:
        cap = float(text)
    except ValueError:
        raise BudgetError("WUSHILAND_MONTHLY_CAP_USD must be a number.") from None
    if not 0 <= cap < float("inf"):
        raise BudgetError("WUSHILAND_MONTHLY_CAP_USD must be zero or more.")
    return cap


def current_month():
    return datetime.now(timezone.utc).strftime("%Y-%m")


def read_ledger():
    path = ledger_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # A damaged ledger must not silently reset the cap.
        raise BudgetError("The spending record is unreadable. Check it before running again.") from None
    if not isinstance(data, dict):
        raise BudgetError("The spending record is unreadable. Check it before running again.")
    return data


def spent_this_month():
    return read_ledger().get(current_month(), {}).get("usd", 0.0)


def cost(model, usage):
    """Estimate the cost of one response from its token counts."""
    input_price, output_price = PRICES.get(model, UNKNOWN_PRICE)
    plain = usage.get("input_tokens") or 0
    cache_write = usage.get("cache_creation_input_tokens") or 0
    cache_read = usage.get("cache_read_input_tokens") or 0
    output = usage.get("output_tokens") or 0
    # Cache writes cost more than plain input. Cache reads are priced high on purpose.
    input_total = plain + cache_write * 1.25 + cache_read * 0.1
    return (input_total * input_price + output * output_price) / 1_000_000


def check(model, input_characters, max_tokens):
    """Stop before a call whose worst case would pass the monthly cap."""
    estimated_input = input_characters // 3
    worst_case = cost(model, {"input_tokens": estimated_input, "output_tokens": max_tokens})
    cap = monthly_cap()
    spent = spent_this_month()
    if spent + worst_case > cap:
        raise BudgetError(
            f"Monthly model cap reached: ${spent:.2f} of ${cap:.2f} used. No call was made."
        )


def record(model, usage):
    """Add one response to this month's total and return its cost."""
    amount = cost(model, usage)
    with LOCK:
        ledger = read_ledger()
        month = ledger.setdefault(current_month(), {"usd": 0.0, "calls": 0, "input_tokens": 0, "output_tokens": 0})
        month["usd"] += amount
        month["calls"] += 1
        month["input_tokens"] += sum(
            usage.get(name) or 0
            for name in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        )
        month["output_tokens"] += usage.get("output_tokens") or 0
        path = ledger_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(ledger, indent=2), encoding="utf-8")
        temporary.replace(path)
    return amount
