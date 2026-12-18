"""Catalog API tests. Set CATALOG_TEST_MONGODB_URI for a dedicated MongoDB server."""

import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode
from uuid import uuid4

from fastapi import FastAPI, Request
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import ConnectionFailure, OperationFailure

from app.routers import products
from app.services.catalog import build_catalog_pipeline, parse_catalog_query


FIXTURE = json.loads((Path(__file__).with_name("fixtures") / "catalog_facets.json").read_text(encoding="utf-8"))
TEST_URI = os.getenv("CATALOG_TEST_MONGODB_URI") or os.getenv("TEST_MONGODB_URI")
app = FastAPI()
app.include_router(products.router, prefix="/api/v1")


async def get_response(query="", path="/api/v1/products"):
    messages = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        messages.append(message)

    await app({
        "type": "http", "http_version": "1.1", "method": "GET", "scheme": "http",
        "path": path, "query_string": query.encode("ascii"), "headers": [],
    }, receive, send)
    body = b"".join(message["body"] for message in messages if message["type"] == "http.response.body")
    return messages[0]["status"], json.loads(body)


class CatalogApiTests(unittest.IsolatedAsyncioTestCase):
    def test_pipeline_keeps_common_conditions_and_omits_only_the_counted_group(self):
        request = Request({"type": "http", "query_string": b"spec.socket=AM4&spec.custom_flag=true"})
        query = parse_catalog_query(
            request, q=" Orbit ", category_id="LSP02", brand_id=["CT01", "CT02", "CT01"],
            socket=["AM5"], ram_type=["DDR4", "DDR5"], capacity_gb=[16, 32],
            capacity_min=17, limit=1, skip=1,
        )
        shared, score, stage = build_catalog_pipeline(query)
        self.assertEqual(shared["$match"], {
            "$text": {"$search": "Orbit"}, "category.id": "LSP02",
            "specs.custom_flag": True, "specs.capacity_gb": {"$gte": 17},
        })
        self.assertEqual(score, {"$set": {"score": {"$meta": "textScore"}}})
        facets = stage["$facet"]
        conditions = {
            "brand.id": {"$in": ["CT01", "CT02"]}, "specs.socket": {"$in": ["AM5"]},
            "specs.ram_type": {"$in": ["DDR4", "DDR5"]}, "specs.capacity_gb": {"$in": [16, 32]},
        }
        self.assertEqual(facets["total"], [{"$match": conditions}, {"$count": "value"}])
        self.assertEqual(facets["items"][:4], [
            {"$match": conditions}, {"$sort": {"score": -1, "sku": 1}}, {"$skip": 1}, {"$limit": 1},
        ])
        for group, field in (
            ("brand", "brand.id"), ("socket", "specs.socket"),
            ("ram_type", "specs.ram_type"), ("capacity_gb", "specs.capacity_gb"),
        ):
            self.assertEqual(facets[group][0], {"$match": {key: val for key, val in conditions.items() if key != field}})

    async def test_invalid_parameters_are_rejected_without_echoing_raw_values(self):
        bad_queries = (
            urlencode({"capacity_gb": "mongodb://private-host"}), "capacity_gb=0", "capacity_gb=1.5",
            "capacity_gb=16&capacity_gb=&capacity_gb=32", "capacity_gb=16&capacity_gb=32GB",
            "capacity_gb=9223372036854775808", "max_price=inf", "min_price=9&max_price=8",
            "spec.key=%5B1%5D", "limit=101", "skip=-1", "sort=invalid",
        )
        with patch.object(products, "get_database") as database:
            for query in bad_queries:
                with self.subTest(query=query):
                    status, body = await get_response(query)
                    self.assertEqual(status, 422)
                    self.assertNotIn("private-host", json.dumps(body))
            database.assert_not_called()

    async def test_database_errors_are_reported_without_driver_details(self):
        for error, expected in ((ConnectionFailure("private-host"), 503), (OperationFailure("private-host"), 500)):
            with self.subTest(status=expected), patch.object(products, "get_database", side_effect=error):
                status, body = await get_response()
                self.assertEqual(status, expected)
                self.assertNotIn("private-host", body["detail"])


@unittest.skipUnless(TEST_URI, "Set CATALOG_TEST_MONGODB_URI for real catalog aggregation tests")
class CatalogMongoTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        client = AsyncIOMotorClient(TEST_URI, serverSelectionTimeoutMS=5000)
        self.addCleanup(client.close)
        name = f"catalog_test_{uuid4().hex}"
        self.addAsyncCleanup(client.drop_database, name)
        self.db = client[name]
        self.products = self.db.products
        await self.products.insert_many([product.copy() for product in FIXTURE["products"]])
        await self.products.create_index(
            [("name", "text"), ("brand.name", "text"), ("description", "text"), ("sku", "text")],
            weights={"name": 10, "brand.name": 5, "description": 1, "sku": 10},
            default_language="none",
        )
        self.enterContext(patch.object(products, "get_database", return_value=self.db))

    async def test_all_fixture_scenarios_through_http(self):
        for case in FIXTURE["cases"]:
            with self.subTest(case=case["id"]):
                status, body = await get_response(case["query"])
                self.assertEqual(status, 200, body)
                expected = case["expected"]
                self.assertEqual([item["sku"] for item in body["items"]], expected["items"])
                self.assertEqual(body["total"], expected["total"])
                self.assertEqual(
                    {group: {str(bucket["value"]): bucket["count"] for bucket in buckets}
                     for group, buckets in body["facets"].items()},
                    expected["facets"],
                )
                self.assertEqual(body["categories"], [{"id": "LSP02", "name": "Mainboard"}, {"id": "LSP03", "name": "RAM"}])
                self.assertEqual(body["brands"], [
                    {"id": "CT01", "name": "Aster"}, {"id": "CT02", "name": "Beryl"}, {"id": "CT03", "name": "Cobalt"},
                ])
                category = parse_qs(case["query"])["category_id"][0]
                expected_options = (
                    {"socket": ["AM4", "AM5", "LGA 1700"], "ram_type": ["DDR4", "DDR5"], "capacity_gb": [], "vram_gb": []}
                    if category == "LSP02"
                    else {"socket": [], "ram_type": ["DDR4", "DDR5"], "capacity_gb": [16, 32], "vram_gb": []}
                )
                self.assertEqual(body["spec_options"], expected_options)

    async def test_repeated_empty_string_filters_do_not_change_results(self):
        unfiltered = "category_id=LSP02&sort=price_asc"
        combined = (
            f"{unfiltered}&q=Orbit&min_price=1500000&max_price=1700000&limit=1&skip=1"
            "&brand_id=CT01&brand_id=CT02&socket=AM5&socket=LGA+1700&ram_type=DDR4&ram_type=DDR5"
        )
        cases = (
            (unfiltered, "&brand_id=&brand_id=&socket=&socket=&ram_type=&ram_type="),
            (combined, "&brand_id=&brand_id=CT01&socket=&socket=AM5&ram_type=&ram_type=DDR5"),
        )
        for query, repeated in cases:
            with self.subTest(query=query):
                status, expected = await get_response(query)
                self.assertEqual(status, 200, expected)
                self.assertEqual(await get_response(query + repeated), (200, expected))

    async def test_default_paging_and_text_order_match_legacy_find(self):
        text = {"$text": {"$search": "Orbit"}}
        legacy = await self.products.find(text, {"score": {"$meta": "textScore"}}).sort(
            [("score", {"$meta": "textScore"}), ("sku", 1)]
        ).to_list(length=50)
        status, body = await get_response("q=Orbit")
        self.assertEqual(status, 200, body)
        self.assertEqual([item["sku"] for item in body["items"]], [item["sku"] for item in legacy])
        self.assertEqual(body["total"], len(legacy))
        first = body["items"][0]
        self.assertEqual(await get_response(path=f"/api/v1/products/{first['sku']}"), (200, first))

    async def test_capacity_types_and_brand_labels(self):
        sample = FIXTURE["products"][-1]
        for index, value in enumerate((0, -1, 16.5, 16.0, "64", [64])):
            await self.products.insert_one({
                **sample, "sku": f"TV2-EXTRA-{index}",
                "brand": {"id": "CT03", "name": "Aardvark"},
                "specs": {"capacity_gb": value},
            })
        status, body = await get_response("capacity_min=0&capacity_gb=16&capacity_gb=64")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["facets"]["capacity_gb"], [
            {"value": 16, "label": "16 GB", "count": 2},
            {"value": 32, "label": "32 GB", "count": 1},
            {"value": 64, "label": "64 GB", "count": 0},
        ])
        self.assertIn({"value": "CT03", "label": "Aardvark", "count": 3}, body["facets"]["brand"])

        status, body = await get_response("brand_id=UNKNOWN&brand_id=CT03&q=Fjord")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["facets"]["brand"], [
            {"value": "CT03", "label": "Aardvark", "count": 1},
            {"value": "UNKNOWN", "label": "UNKNOWN", "count": 0},
        ])
