"""Check the TV2-01 fixture offline by intersecting sets of matching SKUs."""

import json
import re
import unittest
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs


FIXTURE = Path(__file__).with_name("fixtures") / "catalog_facets.json"
GROUPS = {
    "brand": ("brand_id", "brand.id"),
    "socket": ("socket", "specs.socket"),
    "ram_type": ("ram_type", "specs.ram_type"),
    "capacity_gb": ("capacity_gb", "specs.capacity_gb"),
}


def product_value(product, field):
    section, key = field.split(".")
    return product[section].get(key)


def expected_from_products(products, query):
    """Recompute the scenarios in this fixture, including their single-token searches."""
    query = parse_qs(query)
    minimum_capacity = int(query.pop("capacity_min")[0]) if "capacity_min" in query else None
    selections = {}
    for group, (param, field) in GROUPS.items():
        values = query.pop(param, [])
        legacy = query.pop("spec." + param, []) if field.startswith("specs.") else []
        if group == "capacity_gb":
            if not values and minimum_capacity is None:
                values = legacy[-1:]
            selections[group] = set(map(int, values))
        else:
            selections[group] = set(values or [value.strip('"') for value in legacy[-1:]])

    category = query.pop("category_id", [None])[0]
    token = query.pop("q", [""])[0].casefold()
    minimum_price = int(query.pop("min_price", [0])[0])
    maximum_price = int(query.pop("max_price", [2**63 - 1])[0])
    limit = int(query.pop("limit", [50])[0])
    skip = int(query.pop("skip", [0])[0])
    sort = query.pop("sort", [None])[0]
    if sort != "price_asc" or query:
        raise ValueError("Unexpected query in the TV2-01 fixture")

    scope = set()
    value_sets = {}
    for product in products:
        sku = product["sku"]
        text = " ".join((sku, product["name"], product["brand"]["name"], product["description"]))
        capacity = product["specs"].get("capacity_gb", -1)
        if (
            (category is None or product["category"]["id"] == category)
            and minimum_price <= product["price"] <= maximum_price
            and (minimum_capacity is None or capacity >= minimum_capacity)
            and (not token or token in re.findall(r"\w+", text.casefold()))
        ):
            scope.add(sku)

    by_sku = {product["sku"]: product for product in products}
    for group, (_, field) in GROUPS.items():
        value_sets[group] = {
            sku for sku in scope
            if not selections[group] or product_value(by_sku[sku], field) in selections[group]
        }

    matches = scope.intersection(*value_sets.values())
    ordered = sorted(matches, key=lambda sku: (by_sku[sku]["price"], sku))
    facets = {}
    for group, (_, field) in GROUPS.items():
        other_sets = [matched for name, matched in value_sets.items() if name != group]
        candidates = scope.intersection(*other_sets)
        counts = Counter(product_value(by_sku[sku], field) for sku in candidates)
        counts.pop(None, None)
        facets[group] = {str(value): counts[value] for value in counts.keys() | selections[group]}
    return {"items": ordered[skip:skip + limit], "total": len(ordered), "facets": facets}


class CatalogFacetFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_expected_pages_totals_and_counts(self):
        products = self.fixture["products"]
        self.assertEqual(len({product["sku"] for product in products}), len(products))
        for case in self.fixture["cases"]:
            with self.subTest(case=case["id"]):
                self.assertEqual(expected_from_products(products, case["query"]), case["expected"])

    def test_filter_change_scenario_requests_first_page(self):
        cases = {case["id"]: case for case in self.fixture["cases"]}
        before = parse_qs(cases["text_price_page_two"]["query"])
        after = parse_qs(cases["page_reset_after_filter_change"]["query"])
        self.assertEqual(before.pop("skip"), ["1"])
        self.assertEqual(after.pop("skip"), ["0"])
        self.assertEqual(after.pop("ram_type"), ["DDR4"])
        self.assertEqual(before, after)
