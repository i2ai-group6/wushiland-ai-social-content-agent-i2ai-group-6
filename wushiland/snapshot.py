"""Find the folder that holds saved video data."""
import os
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@contextmanager
def saved_data(runtime=None):
    """Point the loaders at local collections and uploads, when there are any."""
    runtime = Path(runtime or ROOT / "runtime")
    previous = os.environ.get("WUSHILAND_BRIGHTDATA_DIR")
    if previous is None and any(runtime.rglob("trends.json")):
        os.environ["WUSHILAND_BRIGHTDATA_DIR"] = str(runtime)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("WUSHILAND_BRIGHTDATA_DIR", None)
