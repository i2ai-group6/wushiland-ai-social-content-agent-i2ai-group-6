"""Carry data between scheduled runs and the hosted page through the shared/ folder.

Use only in a PRIVATE repository: the files hold collected captions, creator names and counts.

python -m wushiland.publish restore   (before a scheduled run)
python -m wushiland.publish save      (after it; needs WUSHILAND_ALLOW_PUBLISH=1)
"""
import argparse
import os
import shutil
import sys
from pathlib import Path

from .snapshot import ROOT

SHARED = ROOT / "shared"
# History and spending records that the next run needs.
STATE = ("alerts.json", "spend.json", "apify/spend.json")
# Collection runs that were started but not finished, one file per run. They are found by
# pattern, so a new search term is carried without changing this list.
PENDING = "apify/pending-*.json"
OLDEST = "capture-apify-00000000T000000Z"


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def restore(runtime, shared):
    """Bring saved state onto a fresh machine without replacing newer local files."""
    runtime, shared = Path(runtime), Path(shared)
    names = [*STATE, *(path.relative_to(shared) for path in shared.glob(PENDING))]
    for name in names:
        if (shared / name).exists() and not (runtime / name).exists():
            copy(shared / name, runtime / name)
    # A restored report stops the same week from being paid for twice.
    for report in (shared / "reports").glob("week-*"):
        if not (runtime / "reports" / report.name).exists():
            copy(report, runtime / "reports" / report.name)
    snapshot = shared / "capture" / "trends.json"
    if snapshot.exists() and not list(runtime.glob("capture-apify-*")):
        copy(snapshot, runtime / OLDEST / "trends.json")


def save(runtime, shared):
    """Copy the newest data and state into the shared folder."""
    runtime, shared = Path(runtime), Path(shared)
    for name in STATE:
        if (runtime / name).exists():
            copy(runtime / name, shared / name)
    for stale in shared.glob(PENDING):
        if not (runtime / stale.relative_to(shared)).exists():
            # A finished run must not stay marked as pending.
            stale.unlink()
    for pending in runtime.glob(PENDING):
        copy(pending, shared / pending.relative_to(runtime))
    captures = sorted(runtime.glob("capture-apify-*/trends.json"))
    if captures:
        copy(captures[-1], shared / "capture" / "trends.json")
    reports = sorted((runtime / "reports").glob("week-*"))
    for report in reports[-8:]:
        copy(report, shared / "reports" / report.name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("restore", "save"))
    parser.add_argument("--runtime", default=str(ROOT / "runtime"))
    parser.add_argument("--shared", default=str(SHARED))
    args = parser.parse_args(argv)
    if args.action == "restore":
        restore(args.runtime, args.shared)
    elif os.getenv("WUSHILAND_ALLOW_PUBLISH") != "1":
        print("Not saved. Set WUSHILAND_ALLOW_PUBLISH=1 only for a private repository.", file=sys.stderr)
        return 1
    else:
        save(args.runtime, args.shared)
    print(f"Shared data {args.action} finished.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
