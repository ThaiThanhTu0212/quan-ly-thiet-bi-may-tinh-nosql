import logging
from typing import Annotated

from bson.codec_options import CodecOptions
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pymongo.errors import ConnectionFailure

from app.database.connection import get_database
from app.models.product import ProductListResponse, ProductPriceChange, ProductResponse
from app.services.catalog import CatalogQuery, list_products, parse_catalog_query
from database.price_history_schema import PRICE_HISTORY_SORT


logger = logging.getLogger(__name__)


class ProductRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()
        if self.response_model is not ProductListResponse:
            return handle

        async def handle_catalog(request: Request):
            try:
                return await handle(request)
            except RequestValidationError as error:
                details = [
                    {key: issue[key] for key in ("loc", "msg", "type")}
                    for issue in error.errors()
                ]
                return JSONResponse(status_code=422, content={"detail": details})

        return handle_catalog


router = APIRouter(prefix="/products", tags=["Products"], route_class=ProductRoute)


@router.get("", response_model=ProductListResponse)
async def get_products(query: Annotated[CatalogQuery, Depends(parse_catalog_query)]):
    """List products and counts for the available catalog filters."""
    try:
        return await list_products(get_database().products, query)
    except ConnectionFailure:
        raise HTTPException(503, "MongoDB chưa sẵn sàng. Vui lòng thử lại.") from None
    except Exception as error:
        logger.error("Catalog query failed (%s).", type(error).__name__)
        raise HTTPException(500, "Không thể tải danh sách sản phẩm.") from None

@router.get("/categories/list")
async def get_categories():
    """Lấy danh sách các danh mục linh kiện (Denormalized Categories)."""
    db = get_database()
    pipeline = [
        {"$group": {"_id": "$category.id", "name": {"$first": "$category.name"}, "count": {"$sum": 1}}},
        {"$project": {"id": "$_id", "name": 1, "count": 1, "_id": 0}},
        {"$sort": {"id": 1}}
    ]
    cursor = db.products.aggregate(pipeline)
    return await cursor.to_list(length=50)

@router.get("/brands/list")
async def get_brands():
    """Lấy danh sách các hãng sản xuất (Denormalized Brands)."""
    db = get_database()
    pipeline = [
        {"$group": {"_id": "$brand.id", "name": {"$first": "$brand.name"}, "count": {"$sum": 1}}},
        {"$project": {"id": "$_id", "name": 1, "count": 1, "_id": 0}},
        {"$sort": {"name": 1}}
    ]
    cursor = db.products.aggregate(pipeline)
    return await cursor.to_list(length=50)

@router.get("/best-sellers", response_model=list[ProductResponse])
async def get_best_sellers(limit: int = Query(8, ge=1, le=30)):
    db = get_database()
    ranking = await db.orders.aggregate([
        {"$match": {"status": "Đã giao"}},
        {"$unwind": "$items"},
        {"$group": {"_id": "$items.sku", "quantity": {"$sum": "$items.quantity"}}},
        {"$sort": {"quantity": -1, "_id": 1}},
    ]).to_list(length=None)
    skus = [item["_id"] for item in ranking]
    products = await db.products.find({"sku": {"$in": skus}}, {"_id": 0}).to_list(length=None)
    by_sku = {product["sku"]: product for product in products}
    return [by_sku[sku] for sku in skus if sku in by_sku][:limit]


@router.get("/compare", response_model=list[ProductResponse])
async def compare_products(skus: list[str] = Query(min_length=2, max_length=4)):
    if not 2 <= len(skus) <= 4 or len(set(skus)) != len(skus) or any(not sku or len(sku) > 64 for sku in skus):
        raise HTTPException(422, "Chọn 2–4 SKU khác nhau để so sánh.")
    docs = await get_database().products.find({"sku": {"$in": skus}}, {"_id": 0}).to_list(4)
    by_sku = {doc["sku"]: doc for doc in docs}
    if any(sku not in by_sku for sku in skus): raise HTTPException(404, "Có linh kiện đã ngừng bán. Hãy bỏ linh kiện đó khỏi bảng so sánh.")
    if len({doc["category"]["id"] for doc in docs}) != 1: raise HTTPException(422, "Chỉ so sánh các linh kiện cùng danh mục.")
    return [by_sku[sku] for sku in skus]


@router.get("/{sku}", response_model=ProductResponse)
async def get_product_by_sku(sku: str):
    """Lấy chi tiết linh kiện theo mã SKU."""
    db = get_database()
    product = await db.products.find_one({"sku": sku}, {"_id": 0})
    if not product:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy linh kiện với SKU: {sku}")
    return product


@router.get('/{sku}/price-history', response_model=list[ProductPriceChange])
async def get_product_price_history(sku: str):
    db = get_database()
    if not await db.products.find_one({'sku': sku}, {'_id': 1}):
        raise HTTPException(404, 'Không tìm thấy linh kiện.')
    history = db.product_price_history.with_options(codec_options=CodecOptions(tz_aware=True))
    rows = await history.find({'sku': sku}).sort(PRICE_HISTORY_SORT).limit(20).to_list(20)
    return [{**row, 'id': str(row['_id'])} for row in rows]
