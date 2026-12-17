"""Inventory ledger helpers and transactional single-SKU manual operations."""
from fastapi import HTTPException
from bson.codec_options import CodecOptions
from pymongo.errors import DuplicateKeyError, OperationFailure
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern
from app.models.inventory import InventoryMovement, MAX_QUANTITY
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from app.services.order_dates import parse_order_date


def ledger_collection(db):
    return db.inventory_movements.with_options(codec_options=CodecOptions(tz_aware=True))


def movement_history_pipeline(query: dict, skip: int, limit: int) -> list[dict]:
    return [
        {'$match': query}, {'$sort': {'created_at': -1, 'movement_id': 1}},
        {'$facet': {'items': [{'$skip': skip}, {'$limit': limit}, {'$project': {'_id': 0}}],
                    'count': [{'$count': 'total'}]}},
    ]


def movement_timestamp(baseline_at: datetime | None = None) -> datetime:
    now = datetime.now(timezone.utc)
    return max(now, parse_order_date(baseline_at)) if baseline_at is not None else now


def new_baseline_timestamp(latest: dict | None) -> datetime:
    # BSON timestamps have millisecond resolution. Keep pre-cutover rows strictly before the baseline.
    return movement_timestamp(parse_order_date(latest['created_at']) + timedelta(milliseconds=1) if latest else None)


async def require_inventory_ready(db):
    indexes = await ledger_collection(db).index_information()
    required = ('idx_unique_inventory_manual_request', 'idx_unique_movement_id',
                'idx_unique_inventory_opening', 'idx_unique_inventory_sale', 'idx_unique_inventory_cancellation')
    if any(not indexes.get(name, {}).get('unique') for name in required):
        raise HTTPException(503, 'Chưa thiết lập index kho. Chạy database/schema_validation.py trước.')


async def ensure_opening_balance(db, product, session, actor_id='system:inventory-transition'):
    """Record an honest cutover balance, never reconstruct historical sales."""
    if product.get('inventory_ledger_version') == 1:
        return product.get('inventory_baseline_at')
    stock = product.get('stock')
    if type(stock) is not int or not 0 <= stock <= MAX_QUANTITY:
        raise HTTPException(409, 'Tồn kho cũ không hợp lệ; cần kiểm tra trước khi chuyển đổi.')
    ledger = ledger_collection(db)
    existing = await ledger.find_one({'sku': product['sku'], 'movement_type': 'opening'}, session=session)
    latest = None if existing else await ledger.find_one(
        {'sku': product['sku']}, {'created_at': 1}, sort=[('created_at', -1)], session=session)
    baseline_at = existing['created_at'] if existing else new_baseline_timestamp(latest)
    # Touch the product in this transaction: a concurrent purchase/delete must conflict.
    result = await db.products.update_one({'_id': product['_id'], 'stock': stock}, {'$set': {
        'inventory_ledger_version': 1, 'inventory_baseline_at': baseline_at}}, session=session)
    if result.matched_count != 1:
        raise HTTPException(409, 'Tồn kho vừa thay đổi khi chuyển đổi số dư. Vui lòng thử lại.')
    if stock > 0 and existing is None:
        await ledger.insert_one(movement_document(
            sku=product['sku'], quantity_delta=stock, movement_type='opening', actor_id=actor_id,
            reason='Số dư tại thời điểm bắt đầu theo dõi kho; không phục dựng giao dịch cũ.',
            request_id='opening_' + sha256(product['sku'].encode()).hexdigest(), created_at=baseline_at), session=session)
    return baseline_at


async def record_order_movement(db, *, sku, quantity, kind, order_code, actor_id, session, legacy=False,
                                baseline_at: datetime | None = None):
    """Caller updates product/order in the same transaction. Unique order/SKU/type guards retries."""
    movement = InventoryMovement(
        sku=sku, quantity_delta=-quantity if kind == 'sale' else quantity,
        movement_type=kind, actor_id=actor_id, order_code=order_code,
        request_id=kind + '_' + sha256(order_code.encode()).hexdigest(), created_at=movement_timestamp(baseline_at),
        reason=('Hoàn kho đơn cũ trước khi có lịch sử biến động' if legacy else
                'Xuất kho khi đặt hàng' if kind == 'sale' else 'Hoàn kho khi hủy đơn'))
    await ledger_collection(db).insert_one(movement.model_dump(mode='python'), session=session)


def movement_document(**values) -> dict:
    """Validate internal values and preserve datetime for BSON encoding."""
    return InventoryMovement(**values).model_dump(mode='python')


def movement_request_key(movement: InventoryMovement) -> dict:
    """One operation may contain several SKUs; each SKU/type is one ledger line."""
    return {key: getattr(movement, key) for key in ('actor_id', 'request_id', 'sku', 'movement_type')}


def same_movement_payload(existing: dict, requested: InventoryMovement) -> bool:
    """Retry ignores server ID/time. Caller must return 409 if payload differs."""
    keys = ('actor_id', 'request_id', 'sku', 'movement_type', 'quantity_delta', 'reason', 'order_code')
    return all(existing.get(key) == getattr(requested, key) for key in keys)


async def apply_manual_movement(db, movement: InventoryMovement):
    if movement.movement_type not in ('receipt', 'adjustment'):
        raise ValueError('Only receipt/adjustment are manual operations')
    # Refuse unsafe writes if the operator has not applied the schema/index setup.
    ledger = ledger_collection(db)
    await require_inventory_ready(db)
    identity = {'actor_id': movement.actor_id, 'request_id': movement.request_id,
                'movement_type': {'$in': ['receipt', 'adjustment']}}

    async def replay(existing, session=None):
        if not same_movement_payload(existing, movement):
            raise HTTPException(409, 'Mã yêu cầu đã được dùng với nội dung khác.')
        product = await db.products.find_one({'sku': movement.sku}, {'stock': 1}, session=session)
        return {'movement': existing, 'current_stock': product['stock'] if product else None, 'replayed': True}

    async def apply(session):
        existing = await ledger.find_one(identity, {'_id': 0}, session=session)
        if existing:
            return await replay(existing, session)
        product = await db.products.find_one({'sku': movement.sku}, session=session)
        if product is None:
            raise HTTPException(404, 'Không tìm thấy linh kiện.')
        stock = product.get('stock')
        if type(stock) is not int or not 0 <= stock <= MAX_QUANTITY:
            raise HTTPException(409, 'Tồn kho hiện tại không hợp lệ. Cần kiểm tra dữ liệu.')
        after = stock + movement.quantity_delta
        if not 0 <= after <= MAX_QUANTITY:
            raise HTTPException(409, 'Điều chỉnh vượt tồn kho hoặc giới hạn số lượng cho phép.')
        baseline_at = await ensure_opening_balance(db, product, session)
        # The exact old value guards concurrent updates even without a products validator.
        result = await db.products.update_one(
            {'_id': product['_id'], 'stock': stock},
            {'$inc': {'stock': movement.quantity_delta}}, session=session)
        if result.modified_count != 1:
            raise HTTPException(409, 'Tồn kho vừa thay đổi. Vui lòng thử lại cùng mã yêu cầu.')
        document = movement.model_dump(mode='python')
        document['created_at'] = movement_timestamp(baseline_at)
        await ledger.insert_one(document, session=session)
        document.pop('_id', None)
        return {'movement': document, 'current_stock': after, 'replayed': False}

    try:
        async with await db.client.start_session() as session:
            return await session.with_transaction(
                apply, read_concern=ReadConcern('snapshot'), write_concern=WriteConcern('majority'))
    except DuplicateKeyError:
        # The winning concurrent request may have committed after our snapshot.
        existing = await ledger.find_one(identity, {'_id': 0})
        if existing:
            return await replay(existing)
        raise HTTPException(409, 'Xung đột mã biến động kho. Vui lòng kiểm tra và thử lại.') from None
    except OperationFailure as error:
        if error.code in (20, 303):
            raise HTTPException(503, 'Nhập và điều chỉnh kho cần MongoDB Atlas hoặc replica set.') from None
        raise
