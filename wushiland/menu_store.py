"""Add and delete drinks on the menu, and save the menu file to GitHub.

The menu file in the repository is the one source of truth. The page writes it on its own
copy so the next plan uses it, and commits it to GitHub so the scheduled jobs and the next
restart of the hosted page use it too.
"""
import base64
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from . import guardrails
from .agent import DATA

PRODUCTS = DATA / "products.json"
REPO_PATH = "wushiland/data/products.json"
API = "https://api.github.com"
DEFAULT_REPO = "i2ai-group6/wushiland-ai-social-content-agent-i2ai-group-6"
MAX_NAME = 60


class MenuError(Exception):
    pass


def problems_with(name, category, categories, products):
    """Why this drink cannot be added, as plain sentences."""
    name = " ".join(name.split())
    found = []
    if not name:
        found.append("Enter the drink's name.")
    elif len(name) > MAX_NAME:
        found.append(f"Keep the name under {MAX_NAME} characters.")
    elif name.lower() in {item["name"].lower() for item in products}:
        found.append("That drink is already on the menu.")
    elif guardrails.check_copy({"hook": name}):
        found.append("The name contains wording the content rules block, such as a price or an offer.")
    if category not in categories:
        found.append("Choose a category from the list.")
    return found


def add_drink(products, name, category, hot=False, popular=False):
    """The menu with one new drink. Shot and profile come from its category."""
    name = " ".join(name.split())
    same = [item for item in products if item["category"] == category]
    found = problems_with(name, category, {item["category"] for item in products}, products)
    if found:
        raise MenuError(" ".join(found))
    drink = {"name": name, "category": category, "profile": same[0]["profile"], "popular": bool(popular),
             "shot": same[0]["shot"], "source": "Added by staff in the app, not yet reviewed", "hot": bool(hot)}
    return products + [drink]


def delete_drink(products, name):
    kept = [item for item in products if item["name"] != name]
    if len(kept) == len(products):
        raise MenuError("That drink is not on the menu.")
    if not kept:
        raise MenuError("The menu cannot be empty.")
    return kept


def dump(products):
    """One drink per line, the same layout as the file in the repository."""
    lines = [json.dumps(item, ensure_ascii=False, separators=(",", ":")) for item in products]
    return "[\n  " + ",\n  ".join(lines) + "\n]\n"


def save_local(products, path=PRODUCTS):
    path.write_text(dump(products), encoding="utf-8")


def call(method, url, token, body=None):
    request = Request(url, method=method, data=json.dumps(body).encode() if body else None, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "Content-Type": "application/json", "User-Agent": "wushiland-menu"})
    try:
        with urlopen(request, timeout=20) as response:
            return json.loads(response.read())
    except HTTPError as error:
        raise MenuError(f"GitHub answered {error.code}.") from error
    except OSError as error:
        raise MenuError("Could not reach GitHub.") from error


def save_github(products, token, repo, branch="main", message="Update the menu from the staff page"):
    """Commit the menu file. Tries once more if the file changed while saving."""
    url = f"{API}/repos/{repo}/contents/{REPO_PATH}"
    for attempt in range(2):
        current = call("GET", f"{url}?ref={branch}", token)
        body = {"message": message, "branch": branch, "sha": current["sha"],
                "content": base64.b64encode(dump(products).encode("utf-8")).decode()}
        try:
            return call("PUT", url, token, body)
        except MenuError as error:
            if attempt or "409" not in str(error):
                raise
