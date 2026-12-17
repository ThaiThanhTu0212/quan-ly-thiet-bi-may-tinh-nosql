"""Admin-only inventory receipt, adjustment and paginated ledger endpoints."""
from datetime import datetime, timezone
from bson.codec_options import CodecOptions
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.errors import OperationFailure
from app.database.connection import get_database
from app.models.inventory import (InventoryMovement, ReceiptRequest, AdjustmentRequest,
                                  InventoryResult, InventoryHistory, InventoryAuditResult, InventoryAuditStatus)
from app.models.user import UserResponse
from app.routers.auth import require_admin, check_origin
from app.services.inventory import apply_manual_movement, movement_history_pipeline
from app.services.inventory_audit import read_inventory_audit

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
    rows = await ledger.aggregate(movement_history_pipeline(query, skip, limit)).to_list(1)
    row = rows[0] if rows else {'items': [], 'count': []}
    return {'items': row['items'], 'total': row['count'][0]['total'] if row['count'] else 0}


@router.get('/audit', response_model=InventoryAuditResult)
async def audit(
    sku: str | None = Query(None, min_length=1, max_length=64, pattern=r'^[a-zA-Z0-9_-]+$'),
    status: InventoryAuditStatus | None = None,
    limit: int = Query(20, ge=1, le=100), skip: int = Query(0, ge=0),
):
    try:
        return await read_inventory_audit(get_database(), sku, status, skip, limit)
    except OperationFailure as error:
        if error.code in (20, 72, 303):
            raise HTTPException(503, 'Đối soát kho cần MongoDB Atlas hoặc replica set hỗ trợ snapshot.') from None
        if error.code == 50:
            raise HTTPException(503, 'Đối soát quá thời gian. Hãy lọc theo SKU và thử lại.') from None
        raise
