import unittest
from datetime import date

from wushiland import guardrails
from wushiland.agent import generate, load, seasonal_catalog


class MenuTests(unittest.TestCase):
    def test_names_are_unique_and_pass_the_content_rules(self):
        names = [product["name"] for product in load("products")]
        self.assertEqual(len(names), len(set(names)))
        for name in names:
            self.assertEqual(guardrails.check_copy({"hook": name}), [], name)

    def test_cold_weeks_leave_out_ice_cream_drinks(self):
        catalog = seasonal_catalog(load("products"), {"fahrenheit": 30})
        for product in catalog:
            self.assertEqual(guardrails.check_copy({"hook": product["name"], "shots": [product["shot"]]}, True),
                             [], product["name"])
        self.assertLess(len(catalog), len(load("products")))

    def test_templates_use_menu_products_all_year(self):
        names = {product["name"] for product in load("products")}
        for start in (date(2027, 1, 4), date(2027, 7, 12)):
            result = generate(start, as_of=start)
            self.assertEqual(len(result["briefs"]), 5)
            self.assertTrue(all(brief["product"] in names for brief in result["briefs"]))


if __name__ == "__main__":
    unittest.main()
