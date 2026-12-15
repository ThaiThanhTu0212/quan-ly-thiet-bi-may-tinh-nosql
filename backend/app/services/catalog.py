"""Read-only product queries for the catalog and its facet counts."""

import json
import math
import re
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import HTTPException, Query, Request
from motor.motor_asyncio import AsyncIOMotorCollection
from pydantic import Field

from app.models.product import ProductListResponse


MAX_BSON_INT = 2**63 - 1
FACET_FIELDS = {
    "brand": "brand.id",
    "socket": "specs.socket",
    "ram_type": "specs.ram_type",
    "capacity_gb": "specs.capacity_gb",
}
SORTS = {
    "newest": {"_id": -1},
    "price_asc": {"price": 1, "sku": 1},
    "price_desc": {"price": -1, "sku": 1},
    "name": {"name": 1, "sku": 1},
}
CatalogSort = Literal["relevance", "newest", "price_asc", "price_desc", "name"]
FacetValue = str | int
Scalar = str | bool | int | float
PositiveBsonInt = Annotated[int, Field(gt=0, le=MAX_BSON_INT)]


@dataclass
class CatalogQuery:
    common: dict
    selections: dict[str, list[Scalar]]
    category_id: str | None
    sort: CatalogSort
    limit: int
    skip: int


def dynamic_spec_filters(params: list[tuple[str, str]]) -> dict[str, Scalar]:
    filters = {}
    for param, raw_value in params:
        if not param.startswith("spec."):
            continue
        key = param.removeprefix("spec.")
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,63}", key) or len(raw_value) > 100:
            raise HTTPException(422, "Tên hoặc giá trị thông số không hợp lệ.")
        try:
            value = json.loads(raw_value)
        except ValueError:
            value = raw_value
        if type(value) not in (bool, int, float, str):
            raise HTTPException(422, "Thông số phải là chuỗi, số hoặc giá trị đúng/sai.")
        if type(value) is int and not -MAX_BSON_INT - 1 <= value <= MAX_BSON_INT:
            raise HTTPException(422, "Giá trị số nguyên của thông số vượt giới hạn.")
        if type(value) is float and not math.isfinite(value):
            raise HTTPException(422, "Giá trị số của thông số phải hữu hạn.")
        filters[f"specs.{key}"] = value
    return filters


def parse_catalog_query(
    request: Request,
    q: Annotated[str | None, Query(max_length=120)] = None,
    category_id: Annotated[str | None, Query()] = None,
    brand_id: Annotated[list[str] | None, Query()] = None,
    min_price: Annotated[float | None, Query(ge=0, allow_inf_nan=False)] = None,
    max_price: Annotated[float | None, Query(ge=0, allow_inf_nan=False)] = None,
    socket: Annotated[list[str] | None, Query()] = None,
    ram_type: Annotated[list[str] | None, Query()] = None,
    capacity_gb: Annotated[list[PositiveBsonInt] | None, Query()] = None,
    vram_min: Annotated[int | None, Query(ge=0, le=MAX_BSON_INT)] = None,
    capacity_min: Annotated[int | None, Query(ge=0, le=MAX_BSON_INT)] = None,
    wattage_min: Annotated[int | None, Query(ge=0, le=MAX_BSON_INT)] = None,
    sort: CatalogSort = "relevance",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    skip: Annotated[int, Query(ge=0)] = 0,
) -> CatalogQuery:
    common = dynamic_spec_filters(request.query_params.multi_items())
    if q and q.strip():
        common["$text"] = {"$search": q.strip()}
    if category_id:
        common["category.id"] = category_id

    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(422, "Giá tối thiểu phải nhỏ hơn hoặc bằng giá tối đa.")
    price = {op: value for op, value in (("$gte", min_price), ("$lte", max_price)) if value is not None}
    if price:
        common["price"] = price

    selected_params = {
        "brand": brand_id,
        "socket": socket,
        "ram_type": ram_type,
        "capacity_gb": capacity_gb,
    }
    selections = {}
    for group, field in FACET_FIELDS.items():
        if field.startswith("specs."):
            legacy = common.pop(field, None)
        else:
            legacy = None
        selected = list(dict.fromkeys(value for value in selected_params[group] or [] if value != ""))
        if selected:
            selections[group] = selected
        elif legacy is not None and (group != "capacity_gb" or capacity_min is None):
            selections[group] = [legacy]

    for field, lower_bound in (
        ("specs.vram_gb", vram_min),
        ("specs.capacity_gb", capacity_min),
        ("specs.wattage", wattage_min),
    ):
        if lower_bound is not None:
            common[field] = {"$gte": lower_bound}

    return CatalogQuery(common, selections, category_id, sort, limit, skip)


def build_catalog_pipeline(query: CatalogQuery) -> list[dict]:
    def match_groups(exclude: str | None = None) -> list[dict]:
        conditions = {
            FACET_FIELDS[group]: {"$in": values}
            for group, values in query.selections.items()
            if group != exclude
        }
        return [{"$match": conditions}] if conditions else []

    pipeline = [{"$match": query.common}]
    order = SORTS.get(query.sort, SORTS["newest"])
    if query.sort == "relevance" and "$text" in query.common:
        pipeline.append({"$set": {"score": {"$meta": "textScore"}}})
        order = {"score": -1, "sku": 1}

    facets = {
        "items": [
            *match_groups(),
            {"$sort": order},
            {"$skip": min(query.skip, MAX_BSON_INT)},
            {"$limit": query.limit},
            {"$project": {"_id": 0}},
        ],
        "total": [*match_groups(), {"$count": "value"}],
    }
    for group, field in FACET_FIELDS.items():
        value = f"${field}"
        value_type = {"$type": value}
        if group == "capacity_gb":
            valid = {"$and": [{"$in": [value_type, ["int", "long"]]}, {"$gt": [value, 0]}]}
        else:
            valid = {"$and": [{"$eq": [value_type, "string"]}, {"$ne": [value, ""]}]}
        facets[group] = [
            *match_groups(exclude=group),
            {"$match": {"$expr": valid}},
            {"$group": {"_id": value, "count": {"$sum": 1}}},
        ]

    pipeline.append({"$facet": facets})
    return pipeline


def _bucket_counts(group: str, rows: list[dict], selected: list[Scalar]) -> dict[FacetValue, int]:
    counts = {row["_id"]: row["count"] for row in rows}
    for value in selected:
        if group == "capacity_gb":
            valid = type(value) is int and value > 0
        else:
            valid = isinstance(value, str) and bool(value)
        if valid:
            counts.setdefault(value, 0)
    return counts


async def list_products(
    products: AsyncIOMotorCollection, query: CatalogQuery
) -> ProductListResponse:
    results = await products.aggregate(build_catalog_pipeline(query)).to_list(length=1)
    result = results[0] if results else {}
    total = result.get("total", [])
    counts = {
        group: _bucket_counts(group, result.get(group, []), query.selections.get(group, []))
        for group in FACET_FIELDS
    }

    # Legacy reference lists keep their original scope and sorting.
    categories = await products.aggregate([
        {"$group": {"_id": "$category.id", "name": {"$first": "$category.name"}}},
        {"$project": {"id": "$_id", "name": 1, "_id": 0}},
        {"$sort": {"id": 1}},
    ]).to_list(length=50)
    brand_name = "$brand.name"
    brand_rows = await products.aggregate([
        {"$group": {
            "_id": "$brand.id",
            "name": {"$first": brand_name},
            "label": {"$min": {"$cond": [
                {"$and": [
                    {"$eq": [{"$type": brand_name}, "string"]},
                    {"$ne": [brand_name, ""]},
                ]},
                brand_name,
                None,
            ]}},
        }},
        {"$sort": {"name": 1}},
    ]).to_list(length=None)
    brands = [{"id": row["_id"], "name": row.get("name")} for row in brand_rows[:50]]
    brand_labels = {row["_id"]: row["label"] for row in brand_rows if row.get("label")}

    scope = {"category.id": query.category_id} if query.category_id else {}
    spec_options = {}
    for key in ("socket", "ram_type", "vram_gb", "capacity_gb"):
        values = await products.distinct(f"specs.{key}", scope)
        expected_type = str if key in {"socket", "ram_type"} else int
        spec_options[key] = sorted(value for value in values if type(value) is expected_type)

    facets = {}
    for group, group_counts in counts.items():
        buckets = []
        for value, count in sorted(group_counts.items()):
            label = str(value)
            if group == "brand":
                label = brand_labels.get(value, label)
            elif group == "capacity_gb":
                label = f"{value} GB"
            buckets.append({"value": value, "label": label, "count": count})
        facets[group] = buckets

    return ProductListResponse(
        items=result.get("items", []),
        total=total[0]["value"] if total else 0,
        categories=categories,
        brands=brands,
        spec_options=spec_options,
        facets=facets,
    )
