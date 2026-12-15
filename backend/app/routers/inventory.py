"""Admin-only inventory receipt, adjustment and paginated ledger endpoints."""
from datetime import datetime, timezone
from bson.codec_options import CodecOptions
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from app.database.connection import get_database
from app.models.inventory import (InventoryMovement, ReceiptRequest, AdjustmentRequest,
                                  InventoryResult, InventoryHistory)
from app.models.user import UserResponse
from app.routers.auth import require_admin, check_origin
from app.services.inventory import apply_manual_movement

router = APIRouter(prefix='/admin/inventory', tags=['Inventory'],
                   dependencies=[Depends(require_admin), Depends(check_origin)])


@router.post('/receipts', response_model=InventoryResult)
async def receipt(payload: ReceiptRequest, user: UserResponse = Depends(require_admin)):
    movement = InventoryMovement(sku=payload.sku, quantity_delta=payload.quantity,
                                 movement_type='receipt', actor_id=user.id,
                                 reason=payload.reason, request_id=payload.request_id)
    return await apply_manual_movement(get_database(), movement)


@router.post('/adjustments', response_model=InventoryResult)
async def adjustment(payload: AdjustmentRequest, user: UserResponse = Depends(require_admin)):
    movement = InventoryMovement(sku=payload.sku, quantity_delta=payload.quantity_delta,
                                 movement_type='adjustment', actor_id=user.id,
                                 reason=payload.reason, request_id=payload.request_id)
    return await apply_manual_movement(get_database(), movement)


@router.get('/movements', response_model=InventoryHistory)
async def history(
    sku: str | None = Query(None, min_length=1, max_length=64, pattern=r'^[a-zA-Z0-9_-]+$'),
    movement_type: Literal['opening', 'receipt', 'adjustment', 'sale', 'cancellation'] | None = Query(None, alias='type'),
    from_date: datetime | None = Query(None, alias='from'),
    to_date: datetime | None = Query(None, alias='to'),
    limit: int = Query(20, ge=1, le=100), skip: int = Query(0, ge=0),
):
    query = {}
    if sku:
        query['sku'] = sku
    if movement_type:
        query['movement_type'] = movement_type
    dates = {}
    for key, value in [('$gte', from_date), ('$lt', to_date)]:
        if value is not None:
            if value.tzinfo is None or value.utcoffset() is None:
                raise HTTPException(422, 'Thời gian phải kèm múi giờ, ví dụ 2026-12-07T00:00:00Z.')
            dates[key] = value.astimezone(timezone.utc)
    if len(dates) == 2 and dates['$gte'] >= dates['$lt']:
        raise HTTPException(422, 'Thời gian bắt đầu phải nhỏ hơn thời gian kết thúc.')
    if dates:
        query['created_at'] = dates
    # A single pipeline returns count/page from the same aggregation input.
    ledger = get_database().inventory_movements.with_options(codec_options=CodecOptions(tz_aware=True))
    rows = await ledger.aggregate([
        {'$match': query}, {'$sort': {'created_at': -1, 'movement_id': 1}},
        {'$facet': {'items': [{'$skip': skip}, {'$limit': limit}, {'$project': {'_id': 0}}],
                    'count': [{'$count': 'total'}]}},
    ]).to_list(1)
    row = rows[0] if rows else {'items': [], 'count': []}
    return {'items': row['items'], 'total': row['count'][0]['total'] if row['count'] else 0}
