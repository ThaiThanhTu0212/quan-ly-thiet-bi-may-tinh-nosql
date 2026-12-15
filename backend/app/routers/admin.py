"""Authenticated administration endpoints."""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from starlette.concurrency import run_in_threadpool
from uuid import uuid4
from pydantic import BaseModel, Field, ConfigDict, ValidationInfo, field_validator
from pymongo.errors import DuplicateKeyError, OperationFailure
from app.database.connection import get_database
from app.models.product import ProductBase
from app.routers.auth import check_origin, require_admin
from app.routers.orders import get_orders, update_order_status
from app.models.user import UserResponse
from app.services.images import UPLOAD_DIR, MAX_IMAGE_BYTES, image_extension, normalize_image_url
from database.product_validation import validate_specs

router = APIRouter(prefix="/admin", tags=["Administration"], dependencies=[Depends(require_admin), Depends(check_origin)])


@router.post("/uploads/images", status_code=201)
async def upload_product_image(file: UploadFile = File(...)):
    try:
        data = await file.read(MAX_IMAGE_BYTES + 1)
        extension = image_extension(data)
        filename = uuid4().hex + extension
        def save():
            UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
            (UPLOAD_DIR / filename).write_bytes(data)
        await run_in_threadpool(save)
        return {"url": "/backend-api/media/" + filename}
    finally:
        await file.close()


class ProductWrite(ProductBase):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    sku: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=1, max_length=200)
    price: float = Field(ge=0, allow_inf_nan=False)
    stock: int = Field(ge=0, strict=True)
    min_stock_alert: int = Field(default=5, ge=0, strict=True)
    images: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("images")
    @classmethod
    def valid_images(cls, values):
        return list(dict.fromkeys(normalize_image_url(value) for value in values))

    @field_validator("category", "brand")
    @classmethod
    def nonempty_labels(cls, value):
        if not value.id.strip() or not value.name.strip():
            raise ValueError("Danh mục và thương hiệu phải có mã và tên")
        value.id = value.id.strip()
        value.name = value.name.strip()
        return value

    @field_validator("specs")
    @classmethod
    def safe_specs(cls, value: dict[str, Any], info: ValidationInfo):
        category = info.data.get("category")
        issues = validate_specs(category.id if category else None, value)
        if issues:
            issue = issues[0]
            raise ValueError(f"{issue.field}: {issue.message}")
        return value


@router.get("/products")
async def list_products(q: str = "", skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    import re
    db = get_database()
    query = {"$or": [{"name": {"$regex": re.escape(q), "$options": "i"}}, {"sku": {"$regex": re.escape(q), "$options": "i"}}]} if q else {}
    return {"total": await db.products.count_documents(query), "items": await db.products.find(query, {"_id": 0}).sort("sku", 1).skip(skip).limit(limit).to_list(limit)}


@router.post("/products", status_code=201)
async def create_product(payload: ProductWrite):
    doc = payload.model_dump()
    try:
        await get_database().products.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(409, "SKU đã tồn tại.") from None
    doc.pop("_id", None)
    return doc


@router.put("/products/{sku}")
async def edit_product(sku: str, payload: ProductWrite):
    if sku != payload.sku:
        raise HTTPException(422, "Không được đổi SKU của linh kiện.")
    result = await get_database().products.update_one({"sku": sku}, {"$set": payload.model_dump()})
    if not result.matched_count: raise HTTPException(404, "Không tìm thấy linh kiện.")
    return payload


@router.delete("/products/{sku}")
async def delete_product(sku: str):
    result = await get_database().products.delete_one({"sku": sku})
    if not result.deleted_count: raise HTTPException(404, "Không tìm thấy linh kiện.")
    return {"deleted": sku}


@router.get("/orders")
async def list_orders(status: str | None = None, skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), user: UserResponse = Depends(require_admin)):
    query = {"status": status} if status else {}
    return {"total": await get_database().orders.count_documents(query), "items": await get_orders(status=status, skip=skip, limit=limit, user=user)}


class StatusWrite(BaseModel):
    status: str = Field(pattern="^(Chờ xác nhận|Đang giao|Đã giao|Đã hủy)$")


@router.patch("/orders/{code}/status")
async def change_status(code: str, payload: StatusWrite):
    try:
        return await update_order_status(code, payload.status)
    except OperationFailure as error:
        if error.code in (20, 303): raise HTTPException(503, "Cần MongoDB Atlas hoặc replica set.") from None
        raise
