"""Shared product-spec rules, a staged MongoDB validator and a read-only audit."""

import argparse
from copy import deepcopy
from dataclasses import asdict, dataclass
import json
import math
import os
from pathlib import Path
import re
import sys


MAX_INT64 = 2**63 - 1
TEXT = {"bsonType": "string", "pattern": r"\S"}
TEXT_LIST = {"bsonType": "array", "items": TEXT}
BOOLEAN = {"bsonType": "bool"}


def number(maximum=MAX_INT64, *, minimum=0, whole=False):
    return {
        "bsonType": ["int", "long"] if whole else ["int", "long", "double"],
        "minimum": minimum,
        "maximum": maximum,
    }


CORE_FIELDS = {
    "LSP01": ("socket", "tdp_watt"),
    "LSP02": ("socket", "ram_type", "form_factor"),
    "LSP03": ("ram_type", "capacity_gb"),
    "LSP04": ("capacity_gb", "storage_type"),
    "LSP05": ("vram_gb", "tdp_watt"),
    "LSP06": ("wattage",),
    "LSP07": ("supported_motherboards",),
    "LSP08": ("supported_sockets",),
    "LSP09": ("resolution", "refresh_rate_hz"),
}

# Keep the established guards on known keys even for products in new categories.
COMMON_RULES = dict.fromkeys(
    (
        "recommended_psu_watt", "length_mm", "max_gpu_length_mm", "height_mm",
        "max_cpu_cooler_height_mm", "max_tdp_cooling_watt", "cores", "threads",
        "ram_slots", "max_ram_gb", "bus_speed_mhz", "modules", "base_clock_ghz",
        "boost_clock_ghz", "cache_mb", "voltage_v", "read_speed_mbps", "write_speed_mbps",
        "rpm", "fan_size_mm", "included_fans", "radiator_size_mm", "screen_size_inch",
        "response_time_ms",
    ),
    number(),
)
COMMON_RULES.update({
    **dict.fromkeys(("socket", "ram_type", "form_factor", "storage_type", "resolution"), TEXT),
    "supported_motherboards": {**TEXT_LIST, "minItems": 1},
    "supported_sockets": {**TEXT_LIST, "minItems": 1},
    "capacity_gb": number(1_000_000, minimum=1, whole=True),
    "vram_gb": number(65_536),
    "tdp_watt": number(10_000),
    "wattage": number(10_000),
    "refresh_rate_hz": number(2_000, minimum=1),
})
CATEGORY_OVERRIDES = {
    "LSP01": {
        "cores": number(1_024, minimum=1, whole=True),
        "threads": number(4_096, minimum=1, whole=True),
        "integrated_gpu": BOOLEAN,
    },
    "LSP03": {
        "modules": {"anyOf": [
            number(1_024, minimum=1, whole=True),
            {"bsonType": "string", "pattern": r"^[1-9][0-9]{0,3} *[xX×] *[1-9][0-9]{0,5} *[Gg][Bb](?![\s\S])"},
        ]},
    },
}

# These names are inventory hints. They are neither equivalent nor rewritten by the validator.
POSSIBLE_ALIASES = {
    "vram": "vram_gb",
    "tdp": "tdp_watt",
    "ramType": "ram_type",
    "capacity": "capacity_gb",
    "storageType": "storage_type",
    "refreshRate": "refresh_rate_hz",
    "supportedSockets": "supported_sockets",
    "supportedMotherboards": "supported_motherboards",
}
MISSING = object()


@dataclass(frozen=True)
class SpecIssue:
    code: str
    field: str
    message: str


def rules_for(category_id):
    return {**COMMON_RULES, **CATEGORY_OVERRIDES.get(category_id, {})}


def _matches_type(value, bson_type):
    if bson_type in ("int", "long"):
        return isinstance(value, int) and not isinstance(value, bool)
    if bson_type == "double":
        return isinstance(value, float)
    if bson_type == "bool":
        return isinstance(value, bool)
    if bson_type == "string":
        return isinstance(value, str)
    return bson_type == "array" and isinstance(value, list)


def _rule_error(value, rule):
    if "anyOf" in rule:
        if not any(_rule_error(value, alternative) is None for alternative in rule["anyOf"]):
            return "invalid_format", "Cần số thanh nguyên dương hoặc dạng bộ RAM như 2x8GB."
        return None
    types = rule["bsonType"]
    if not any(_matches_type(value, kind) for kind in (types if isinstance(types, list) else [types])):
        return "wrong_type", f"Kiểu BSON mong đợi: {types}."
    if "minimum" in rule:
        if (isinstance(value, float) and not math.isfinite(value)) or not rule["minimum"] <= value <= rule["maximum"]:
            return "out_of_range", f"Cần số hữu hạn từ {rule['minimum']} đến {rule['maximum']}."
    if "pattern" in rule and not re.search(rule["pattern"], value):
        return "invalid_format", "Chuỗi cần có nội dung."
    if "items" in rule:
        if len(value) < rule["minItems"]:
            return "invalid_format", "Danh sách cần có ít nhất một phần tử."
        if any(_rule_error(item, rule["items"]) for item in value):
            return "invalid_format", "Danh sách chỉ nhận chuỗi có nội dung."
    return None


def _check_custom_values(value, field):
    if isinstance(value, dict):
        for key, item in value.items():
            if not key or key.startswith("$") or "." in key or "\x00" in key:
                yield SpecIssue("invalid_key", field, "Tên thông số không hợp lệ.")
            else:
                yield from _check_custom_values(item, f"{field}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _check_custom_values(item, f"{field}[{index}]")
    elif isinstance(value, float) and not math.isfinite(value):
        yield SpecIssue("out_of_range", field, "Thông số phải hữu hạn.")
    elif isinstance(value, int) and not -MAX_INT64 - 1 <= value <= MAX_INT64:
        yield SpecIssue("out_of_range", field, "Số nguyên vượt giới hạn BSON 64 bit.")


def validate_specs(category_id, specs=MISSING, *, require_core=False):
    """Return validation issues without coercing, defaulting or changing input."""
    required = CORE_FIELDS.get(category_id, ()) if require_core else ()
    if specs is MISSING:
        specs = {}
    if not isinstance(specs, dict):
        return [SpecIssue("wrong_type", "specs", "Thông số phải là object.")]
    issues = [SpecIssue("missing", f"specs.{key}", "Thiếu thông số cốt lõi.") for key in required if key not in specs]
    rules = rules_for(category_id)
    for key, rule in rules.items():
        if key in specs and (error := _rule_error(specs[key], rule)):
            issues.append(SpecIssue(error[0], f"specs.{key}", error[1]))
    issues.extend(_check_custom_values(specs, "specs"))
    return issues


def with_product_specs_validator(base_validator, *, require_core):
    """Build a candidate validator from PRODUCT_SCHEMA without mutating or applying it."""
    candidate = deepcopy(base_validator)
    schema = candidate["$jsonSchema"]
    # Common rules live once at the top level. Overridden keys are validated in oneOf.
    overridden_keys = {key for rules in CATEGORY_OVERRIDES.values() for key in rules}
    schema["properties"]["specs"]["properties"] = deepcopy({
        key: rule for key, rule in COMMON_RULES.items() if key not in overridden_keys
    })
    variants = []
    for category_id, fields in CORE_FIELDS.items():
        rules = rules_for(category_id)
        branch = {"properties": {
            "category": {"properties": {"id": {"enum": [category_id]}}},
            "specs": {"properties": {
                key: deepcopy(rule) for key, rule in rules.items() if key in overridden_keys
            }},
        }}
        if require_core:
            branch["required"] = ["specs"]
            branch["properties"]["specs"]["required"] = list(fields)
        variants.append(branch)
    variants.append({"properties": {
        "category": {"properties": {"id": {"not": {"enum": list(CORE_FIELDS)}}}},
        "specs": {"properties": {
            key: deepcopy(rule) for key, rule in COMMON_RULES.items() if key in overridden_keys
        }},
    }})
    schema["oneOf"] = variants
    return candidate


def audit_product(product):
    category = product.get("category")
    category_id = category.get("id") if isinstance(category, dict) else None
    specs = product.get("specs", MISSING)
    valid_id = isinstance(category_id, str) and bool(category_id.strip())
    category_id = category_id if valid_id else None
    issues = validate_specs(category_id, specs, require_core=True)
    if not valid_id:
        issues.append(SpecIssue("missing_or_invalid_category", "category.id", "Thiếu mã danh mục hợp lệ."))
    elif category_id not in CORE_FIELDS:
        issues.append(SpecIssue("unmapped_category", "category.id", "Danh mục dùng quy tắc thông số chung."))
    if isinstance(specs, dict):
        modules = specs.get("modules")
        if category_id == "LSP03" and isinstance(modules, str):
            if _rule_error(modules, CATEGORY_OVERRIDES["LSP03"]["modules"]) is None:
                issues.append(SpecIssue("legacy_format", "specs.modules", "Định dạng bộ RAM dạng chuỗi đang được giữ nguyên."))
        for alias, canonical in POSSIBLE_ALIASES.items():
            if alias in specs:
                issues.append(SpecIssue("possible_alias", f"specs.{alias}", f"Kiểm tra tên chuẩn {canonical}."))
    return {"sku": product.get("sku"), "category_id": category_id, "issues": [asdict(issue) for issue in issues]}


def report(products):
    scanned = flagged = 0
    for product in products:
        scanned += 1
        finding = audit_product(product)
        if finding["issues"]:
            flagged += 1
            print(json.dumps(finding, ensure_ascii=False))
    return {"scanned": scanned, "flagged": flagged}


def main():
    parser = argparse.ArgumentParser(description="Kiểm kê chỉ đọc thông số sản phẩm theo SKU và danh mục.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--seed", type=Path)
    source.add_argument("--database")
    parser.add_argument("--sku")
    parser.add_argument("--category")
    args = parser.parse_args()
    query = {}
    if args.sku is not None:
        query["sku"] = args.sku
    if args.category is not None:
        query["category.id"] = args.category
    if args.seed:
        products = json.loads(args.seed.read_text(encoding="utf-8-sig"))["products"]
        counts = report(
            item for item in products
            if (args.sku is None or item.get("sku") == args.sku)
            and (args.category is None or (
                isinstance(item.get("category"), dict) and item["category"].get("id") == args.category
            ))
        )
    else:
        from pymongo import MongoClient
        from pymongo.errors import PyMongoError

        uri = os.getenv("PRODUCT_AUDIT_MONGODB_URI")
        if not uri:
            parser.error("Cần PRODUCT_AUDIT_MONGODB_URI dành cho kiểm kê chỉ đọc.")
        try:
            with MongoClient(uri, serverSelectionTimeoutMS=5000) as client:
                counts = report(client[args.database].products.find(query, {"_id": 0, "sku": 1, "category": 1, "specs": 1}))
        except PyMongoError as error:
            print(f"Kiểm kê MongoDB thất bại ({type(error).__name__}).", file=sys.stderr)
            return 1
    print(json.dumps(counts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
