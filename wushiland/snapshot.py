"""Find the folder that holds saved video data."""
import json
import os
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def newest_stamp(folder):
    """The latest collection time among the real snapshots in a folder."""
    stamps = []
    for path in Path(folder).rglob("trends.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("mode") in ("live", "imported"):
            stamps.append(str(data.get("generated_at", "")))
    return max(stamps, default="")


@contextmanager
def saved_data(runtime=None, shared=None):
    """Point the loaders at the newest data: local collections or the shared folder."""
    runtime = Path(runtime or ROOT / "runtime")
    shared = Path(shared or ROOT / "shared")
    previous = os.environ.get("WUSHILAND_BRIGHTDATA_DIR")
    if previous is None:
        folders = [(newest_stamp(folder), folder) for folder in (runtime, shared)]
        stamp, folder = max(folders, key=lambda item: item[0])
        if stamp:
            os.environ["WUSHILAND_BRIGHTDATA_DIR"] = str(folder)
        elif any(runtime.rglob("trends.json")):
            os.environ["WUSHILAND_BRIGHTDATA_DIR"] = str(runtime)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("WUSHILAND_BRIGHTDATA_DIR", None)
