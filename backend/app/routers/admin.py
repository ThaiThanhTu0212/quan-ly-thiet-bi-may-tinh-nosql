"""Authenticated administration endpoints."""
import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from starlette.concurrency import run_in_threadpool
from uuid import uuid4
from pydantic import BaseModel, Field, ConfigDict, ValidationInfo, field_validator
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, OperationFailure
from app.database.connection import get_database
from app.models.product import ProductBase, decode_catalog_price
from app.routers.auth import check_origin, require_admin
from app.routers.orders import get_orders, update_order_status
from app.models.user import UserResponse
from app.services.images import UPLOAD_DIR, MAX_IMAGE_BYTES, image_extension, normalize_image_url
from database.product_validation import validate_specs
from app.models.inventory import MAX_QUANTITY
from app.services.inventory import require_inventory_ready, movement_document, ledger_collection
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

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
    stock: int = Field(ge=0, le=MAX_QUANTITY, strict=True)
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


class ProductCreate(ProductWrite):
    request_id: str = Field(default_factory=lambda: uuid4().hex, min_length=8, max_length=100, pattern=r'^[a-zA-Z0-9_-]+$')


class ProductUpdate(ProductWrite):
    stock: int | None = Field(default=None, ge=0, le=MAX_QUANTITY, strict=True)
    price: float | None = Field(default=None, ge=0, allow_inf_nan=False)

    @field_validator('price')
    @classmethod
    def reject_null_price(cls, value):
        if value is None:
            raise ValueError('Giá bán không được để trống.')
        return value


@router.post("/products", status_code=201)
async def create_product(payload: ProductCreate, user: UserResponse = Depends(require_admin)):
    db = get_database()
    await require_inventory_ready(db)
    data = payload.model_dump(exclude={'request_id'})
    fingerprint = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

    def same_creation(existing):
        if (existing.get('creation_request_id') != payload.request_id or
            existing.get('creation_actor_id') != user.id or existing.get('creation_payload_hash') != fingerprint):
            raise HTTPException(409, 'SKU đã tồn tại hoặc mã tạo sản phẩm đã dùng cho nội dung khác.')
        return ProductWrite.model_validate({key: existing[key] for key in ProductWrite.model_fields if key in existing}).model_dump()

    async def create(session):
        existing = await db.products.find_one({'sku': payload.sku}, session=session)
        if existing:
            return same_creation(existing)
        if await ledger_collection(db).find_one({'sku': payload.sku}, session=session):
            raise HTTPException(409, 'SKU đã có lịch sử kho, không được tái sử dụng.')
        if await db.product_price_history.find_one({'sku': payload.sku}, {'_id': 1}, session=session):
            raise HTTPException(409, 'SKU đã có lịch sử giá, không được tái sử dụng.')
        now = datetime.now(timezone.utc)
        doc = {**data, 'inventory_ledger_version': 1, 'inventory_baseline_at': now,
               'creation_request_id': payload.request_id, 'creation_actor_id': user.id,
               'creation_payload_hash': fingerprint}
        await db.products.insert_one(doc, session=session)
        if payload.stock:
            await ledger_collection(db).insert_one(movement_document(
                sku=payload.sku, quantity_delta=payload.stock, movement_type='opening', actor_id=user.id,
                reason='Tồn đầu kỳ khi tạo sản phẩm', request_id=payload.request_id, created_at=now), session=session)
        return data

    try:
        async with await db.client.start_session() as session:
            return await session.with_transaction(create, read_concern=ReadConcern('snapshot'), write_concern=WriteConcern('majority'))
    except DuplicateKeyError:
        existing = await db.products.find_one({'sku': payload.sku})
        if existing:
            return same_creation(existing)
        raise HTTPException(409, 'Xung đột SKU hoặc tồn đầu kỳ.') from None
    except OperationFailure as error:
        if error.code in (20, 303):
            raise HTTPException(503, 'Tạo sản phẩm cần MongoDB Atlas hoặc replica set.') from None
        raise


@router.put("/products/{sku}")
async def edit_product(sku: str, payload: ProductUpdate):
    if sku != payload.sku:
        raise HTTPException(422, "Không được đổi SKU của linh kiện.")
    db = get_database()
    changes = payload.model_dump(exclude={'stock', 'price'})
    requested_price = payload.price
    projection = {'_id': 0, 'creation_payload_hash': 0, 'creation_actor_id': 0, 'creation_request_id': 0}

    async def current_product(session=None):
        product = await db.products.find_one({'sku': sku}, session=session)
        if product is None:
            raise HTTPException(404, 'Không tìm thấy linh kiện.')
        if payload.stock is not None and payload.stock != product['stock']:
            raise HTTPException(409, 'Không sửa tồn kho tại đây. Hãy dùng chức năng nhập/điều chỉnh kho.')
        return product

    current = await current_product()
    if requested_price is None or requested_price == decode_catalog_price(current['price']):
        query = {'_id': current['_id']}
        if payload.stock is not None:
            query['stock'] = payload.stock
        updated = await db.products.find_one_and_update(
            query, {'$set': changes}, projection=projection, return_document=ReturnDocument.AFTER,
        )
        if updated is None:
            raise HTTPException(409, 'Sản phẩm vừa thay đổi. Vui lòng tải lại.')
        updated['price'] = decode_catalog_price(updated['price'])
        return updated

    async def edit_with_price(session):
        product = await current_product(session)
        old_price = product['price']
        price_changed = requested_price != decode_catalog_price(old_price)
        fields = {**changes, 'price': requested_price} if price_changed else changes
        updated = await db.products.find_one_and_update(
            {'_id': product['_id']}, {'$set': fields}, projection=projection,
            return_document=ReturnDocument.AFTER, session=session,
        )
        if updated is None:
            raise HTTPException(409, 'Sản phẩm vừa thay đổi. Vui lòng tải lại.')
        if price_changed:
            await db.product_price_history.insert_one({
                'sku': sku, 'old_price': old_price, 'new_price': requested_price,
                'changed_at': datetime.now(timezone.utc),
            }, session=session)
        updated['price'] = decode_catalog_price(updated['price'])
        return updated

    try:
        async with await db.client.start_session() as session:
            return await session.with_transaction(
                edit_with_price, read_concern=ReadConcern('snapshot'), write_concern=WriteConcern('majority'),
            )
    except OperationFailure as error:
        if error.code in (20, 303):
            raise HTTPException(503, 'Đổi giá cần MongoDB Atlas hoặc replica set.') from None
        if error.code == 121:
            raise HTTPException(500, 'Không thể lưu thay đổi giá. Vui lòng thử lại.') from None
        raise


@router.delete("/products/{sku}")
async def delete_product(sku: str):
    db = get_database()
    async def remove(session):
        product = await db.products.find_one({'sku': sku}, session=session)
        if product is None:
            raise HTTPException(404, 'Không tìm thấy linh kiện.')
        # Stronger than pending-only: preserve references for all historical orders/ledger.
        if (await db.orders.find_one({'items.sku': sku}, {'_id': 1}, session=session) or
            await ledger_collection(db).find_one({'sku': sku}, {'_id': 1}, session=session)):
            raise HTTPException(409, 'Không xóa SKU đã có đơn hàng hoặc lịch sử kho.')
        result = await db.products.delete_one({'_id': product['_id']}, session=session)
        if result.deleted_count != 1:
            raise HTTPException(409, 'Sản phẩm vừa thay đổi. Vui lòng tải lại.')
        return {'deleted': sku}
    try:
        async with await db.client.start_session() as session:
            return await session.with_transaction(remove, read_concern=ReadConcern('snapshot'), write_concern=WriteConcern('majority'))
    except OperationFailure as error:
        if error.code in (20, 303):
            raise HTTPException(503, 'Xóa sản phẩm cần MongoDB Atlas hoặc replica set.') from None
        raise


@router.get("/orders")
async def list_orders(status: str | None = None, skip: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), user: UserResponse = Depends(require_admin)):
    query = {"status": status} if status else {}
    return {"total": await get_database().orders.count_documents(query), "items": await get_orders(status=status, skip=skip, limit=limit, user=user)}


class StatusWrite(BaseModel):
    status: str = Field(pattern="^(Chờ xác nhận|Đang giao|Đã giao|Đã hủy)$")


@router.patch("/orders/{code}/status")
async def change_status(code: str, payload: StatusWrite, user: UserResponse = Depends(require_admin)):
    try:
        return await update_order_status(code, payload.status, user)
    except OperationFailure as error:
        if error.code in (20, 303): raise HTTPException(503, "Cần MongoDB Atlas hoặc replica set.") from None
        raise
