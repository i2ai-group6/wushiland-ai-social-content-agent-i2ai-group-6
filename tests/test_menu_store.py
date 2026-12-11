import base64
import json
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError

from wushiland import menu_store
from wushiland.agent import load, seasonal_catalog
from wushiland.menu_store import MenuError


class Reply:
    def __init__(self, data):
        self.body = json.dumps(data).encode()

    def __enter__(self):
        return BytesIO(self.body)

    def __exit__(self, *args):
        return False


class MenuStoreTests(unittest.TestCase):
    def setUp(self):
        self.products = load("products")

    def test_a_new_drink_copies_shot_and_profile_from_its_category(self):
        menu = menu_store.add_drink(self.products, "  Hojicha   Latte ", "Tea Latte", hot=True)
        new = menu[-1]
        self.assertEqual(new["name"], "Hojicha Latte")
        self.assertTrue(new["hot"])
        self.assertFalse(new["popular"])
        self.assertEqual(new["shot"], next(i for i in self.products if i["category"] == "Tea Latte")["shot"])
        self.assertEqual(len(menu), len(self.products) + 1)

    def test_bad_drinks_are_refused(self):
        for name, category in (("", "Tea Latte"), ("matcha latte", "Matcha Drinks"), ("Half price Tea", "Brew Tea"),
                               ("Fine Tea", "Not A Category"), ("x" * 61, "Brew Tea")):
            with self.assertRaises(MenuError, msg=name):
                menu_store.add_drink(self.products, name, category)

    def test_delete_and_the_planner_uses_the_new_menu(self):
        menu = menu_store.delete_drink(self.products, "Matcha Latte")
        self.assertNotIn("Matcha Latte", {i["name"] for i in menu})
        with self.assertRaises(MenuError):
            menu_store.delete_drink(menu, "Matcha Latte")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "products.json"
            menu_store.save_local(menu_store.add_drink(menu, "Hojicha Latte", "Tea Latte"), path)
            saved = json.loads(path.read_text(encoding="utf-8"))
        names = {i["name"] for i in seasonal_catalog(saved, {"fahrenheit": 70})}
        self.assertIn("Hojicha Latte", names)
        self.assertNotIn("Matcha Latte", names)

    def test_the_file_keeps_one_drink_per_line(self):
        text = menu_store.dump(self.products)
        self.assertEqual(text.count("\n"), len(self.products) + 2)
        self.assertEqual(json.loads(text), self.products)

    def test_save_to_github_sends_the_file_with_its_sha(self):
        seen = []

        def fake(request, timeout=0):
            seen.append(request)
            return Reply({"sha": "abc"} if request.get_method() == "GET" else {"commit": {}})

        with patch("wushiland.menu_store.urlopen", fake):
            menu_store.save_github(self.products, "token", "owner/repo")
        self.assertEqual([r.get_method() for r in seen], ["GET", "PUT"])
        body = json.loads(seen[1].data)
        self.assertEqual(body["sha"], "abc")
        self.assertEqual(base64.b64decode(body["content"]).decode(), menu_store.dump(self.products))
        self.assertIn("owner/repo/contents/wushiland/data/products.json", seen[1].full_url)

    def test_one_retry_when_the_file_changed_and_a_clear_error_otherwise(self):
        calls = []

        def conflict_once(request, timeout=0):
            calls.append(request.get_method())
            if request.get_method() == "PUT" and calls.count("PUT") == 1:
                raise HTTPError(request.full_url, 409, "conflict", {}, None)
            return Reply({"sha": "abc"})

        with patch("wushiland.menu_store.urlopen", conflict_once):
            menu_store.save_github(self.products, "token", "owner/repo")
        self.assertEqual(calls, ["GET", "PUT", "GET", "PUT"])

        def denied(request, timeout=0):
            raise HTTPError(request.full_url, 403, "no", {}, None)

        with patch("wushiland.menu_store.urlopen", denied):
            with self.assertRaisesRegex(MenuError, "403"):
                menu_store.save_github(self.products, "token", "owner/repo")


if __name__ == "__main__":
    unittest.main()
