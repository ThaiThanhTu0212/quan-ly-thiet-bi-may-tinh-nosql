"""Product validator tests. Use TEST_MONGODB_URI for a separate MongoDB server."""

from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from uuid import uuid4

from pydantic import ValidationError
from pymongo import MongoClient
from pymongo.errors import WriteError

from app.routers.admin import ProductWrite
from database.product_validation import CORE_FIELDS, audit_product, validate_specs, with_product_specs_validator
from database.schema_validation import PRODUCT_SCHEMA


BACKEND = Path(__file__).resolve().parents[1]
SEED = json.loads((BACKEND / "database/seed_data.json").read_text(encoding="utf-8-sig"))["products"]
CASES = {
    "LSP01": ("tdp_watt", -1),
    "LSP02": ("form_factor", "  "),
    "LSP03": ("capacity_gb", 16.5),
    "LSP04": ("storage_type", ["SSD"]),
    "LSP05": ("vram_gb", "12"),
    "LSP06": ("wattage", 10_001),
    "LSP07": ("supported_motherboards", []),
    "LSP08": ("supported_sockets", ["AM4", None]),
    "LSP09": ("refresh_rate_hz", True),
}
EXAMPLES = {row["category"]["id"]: row for row in SEED}
TEST_URI = os.getenv("TEST_MONGODB_URI")


class ProductSpecTests(unittest.TestCase):
    def test_seed_and_legacy_ram_round_trip(self):
        self.assertEqual(len(SEED), 26)
        flags = {}
        for row in SEED:
            with self.subTest(sku=row["sku"]):
                self.assertEqual(validate_specs(row["category"]["id"], row["specs"], require_core=True), [])
                self.assertEqual(ProductWrite(**row).specs, row["specs"])
                result = audit_product(row)
                if result["issues"]:
                    flags[row["sku"]] = [issue["code"] for issue in result["issues"]]
        self.assertEqual(flags, {sku: ["legacy_format"] for sku in ("SP08", "SP09", "SP10")})

    def test_known_categories_validate_values_and_report_missing_core(self):
        self.assertEqual(set(CASES), set(CORE_FIELDS))
        for category, (key, bad) in CASES.items():
            with self.subTest(category=category):
                row = deepcopy(EXAMPLES[category])
                self.assertEqual(validate_specs(category, row["specs"], require_core=True), [])
                row["specs"][key] = bad
                self.assertEqual(validate_specs(category, row["specs"])[0].field, f"specs.{key}")
                with self.assertRaises(ValidationError):
                    ProductWrite(**row)
                del row["specs"][key]
                self.assertEqual(validate_specs(category, row["specs"], require_core=True)[0].code, "missing")
                self.assertNotIn(key, ProductWrite(**row).specs)

    def test_modules_accepts_kit_or_positive_integer_only_for_ram(self):
        row = EXAMPLES["LSP03"]
        for value in (2, "2x8GB", "2 × 8 GB"):
            with self.subTest(value=value):
                self.assertEqual(ProductWrite(**{**row, "specs": {"modules": value}}).specs["modules"], value)
        for value in ("2", "two sticks", "2x0GB", "2x8GB extra", 0, True, 1.5):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                ProductWrite(**{**row, "specs": {"modules": value}})
        self.assertTrue(validate_specs("LSP01", {"modules": "2x8GB"}))

    def test_custom_keys_optional_specs_and_alias_audit(self):
        row = EXAMPLES["LSP05"]
        specs = {"vram": 8, "details": {"profiles": [None, False, {"label": "OC"}]}, "custom_note": ""}
        payload = ProductWrite(**{**row, "specs": specs})
        self.assertEqual(payload.specs, specs)
        flags = audit_product({**row, "specs": specs})["issues"]
        self.assertIn(("specs.vram", "possible_alias"), {(item["field"], item["code"]) for item in flags})
        self.assertIn(("specs.vram_gb", "missing"), {(item["field"], item["code"]) for item in flags})
        self.assertEqual(ProductWrite(**{**row, "category": {"id": "LSP99", "name": "Other"}, "specs": {}}).specs, {})
        for bad in ({"ext": {"$bad": 1}}, {"ext": [{"a.b": 1}]}, {"ext": float("nan")}):
            with self.assertRaises(ValidationError):
                ProductWrite(**{**row, "specs": bad})

    def test_candidate_does_not_mutate_base(self):
        before = deepcopy(PRODUCT_SCHEMA)
        strict = with_product_specs_validator(PRODUCT_SCHEMA, require_core=True)
        optional = with_product_specs_validator(PRODUCT_SCHEMA, require_core=False)
        self.assertEqual(PRODUCT_SCHEMA, before)
        self.assertEqual(len(strict["$jsonSchema"]["oneOf"]), 10)
        self.assertIn("required", strict["$jsonSchema"]["oneOf"][0])
        self.assertNotIn("required", optional["$jsonSchema"]["oneOf"][0])


@unittest.skipUnless(TEST_URI, "TEST_MONGODB_URI is required for real product validation tests")
class ProductSchemaMongoTests(unittest.TestCase):
    def setUp(self):
        client = MongoClient(TEST_URI, serverSelectionTimeoutMS=5000)
        name = f"tv2_product_validation_test_{uuid4().hex}"
        self.addCleanup(client.close)
        self.addCleanup(client.drop_database, name)
        self.db = client[name]

    def test_mongodb_accepts_seed_and_rejects_invalid_writes(self):
        products = self.db.create_collection(
            "products", validator=with_product_specs_validator(PRODUCT_SCHEMA, require_core=True)
        )
        products.insert_many(deepcopy(SEED))
        self.assertEqual(products.count_documents({}), 26)
        for category, (key, bad) in CASES.items():
            with self.subTest(category=category):
                row = deepcopy(EXAMPLES[category])
                row["specs"][key] = bad
                with self.assertRaises(WriteError) as caught:
                    products.insert_one(row)
                self.assertEqual(caught.exception.code, 121)
                with self.assertRaises(WriteError) as caught:
                    products.update_one({"sku": row["sku"]}, {"$unset": {f"specs.{key}": ""}})
                self.assertEqual(caught.exception.code, 121)
        self.assertEqual(products.count_documents({}), 26)

    def test_optional_mode_and_read_only_inventory(self):
        products = self.db.create_collection(
            "products", validator=with_product_specs_validator(PRODUCT_SCHEMA, require_core=False)
        )
        row = {**EXAMPLES["LSP05"], "specs": {"vram": 8, "custom": {"feature": True}}}
        products.insert_one(row)
        with self.assertRaises(WriteError):
            products.update_one({"sku": row["sku"]}, {"$set": {"specs.vram_gb": "8"}})
        before = products.find_one({"sku": row["sku"]})
        result = subprocess.run(
            [sys.executable, "-B", "database/product_validation.py", "--database", self.db.name,
             "--category", "LSP05", "--sku", row["sku"]],
            cwd=BACKEND,
            env={**os.environ, "PRODUCT_AUDIT_MONGODB_URI": TEST_URI, "PYTHONIOENCODING": "utf-8"},
            capture_output=True, encoding="utf-8", check=True,
        )
        finding, counts = map(json.loads, result.stdout.splitlines())
        self.assertEqual(finding["sku"], row["sku"])
        self.assertEqual(counts, {"scanned": 1, "flagged": 1})
        self.assertEqual(products.find_one({"sku": row["sku"]}), before)
