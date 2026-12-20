"""Sales reporting from delivered-order snapshots."""
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from app.database.connection import get_database
from app.routers.auth import require_admin

router = APIRouter(prefix='/analytics', tags=['Analytics'], dependencies=[Depends(require_admin)])
DELIVERED = {'status': 'Đã giao'}
VIETNAM_TIME = timezone(timedelta(hours=7))
SNAPSHOT_REVENUE = {'$sum': {'$multiply': ['$items.quantity', '$items.unit_price']}}
SalesPeriod = tuple[datetime, datetime]


def sales_period(
    start_date: Annotated[str | None, Query(description='Ngày tạo đơn bắt đầu (YYYY-MM-DD, giờ Việt Nam)')] = None,
    end_date: Annotated[str | None, Query(description='Ngày tạo đơn kết thúc, tính cả ngày (YYYY-MM-DD, giờ Việt Nam)')] = None,
) -> SalesPeriod | None:
    if start_date is None and end_date is None:
        return None
    if start_date is None or end_date is None:
        raise HTTPException(422, 'Vui lòng cung cấp cả ngày bắt đầu và ngày kết thúc.')
    if not all(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value) for value in (start_date, end_date)):
        raise HTTPException(422, 'Ngày bắt đầu và ngày kết thúc phải theo định dạng YYYY-MM-DD.')
    try:
        start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    except ValueError:
        raise HTTPException(422, 'Ngày bắt đầu hoặc ngày kết thúc không hợp lệ.') from None
    if end < start:
        raise HTTPException(422, 'Ngày kết thúc phải bằng hoặc sau ngày bắt đầu.')

    try:
        return (
            datetime.combine(start, time.min, VIETNAM_TIME).astimezone(timezone.utc),
            datetime.combine(end + timedelta(days=1), time.min, VIETNAM_TIME).astimezone(timezone.utc),
        )
    except OverflowError:
        raise HTTPException(422, 'Khoảng ngày nằm ngoài phạm vi hỗ trợ.') from None


async def require_bson_order_dates(orders):
    if await orders.find_one({
        **DELIVERED, '$expr': {'$ne': [{'$type': '$dates.created_at'}, 'date']},
    }, {'_id': 1}):
        raise HTTPException(409, 'Cần chuyển đổi ngày tạo của đơn đã giao sang BSON Date trước khi lọc theo ngày. '
                                'Xem hướng dẫn bằng scripts/migrate_order_dates.py --help.')


def sales_items_pipeline(period: SalesPeriod | None):
    match = dict(DELIVERED)
    if period is not None:
        start, end = period
        match['dates.created_at'] = {'$gte': start, '$lt': end}
    return [{'$match': match}, {'$unwind': '$items'}]


def monthly_pipeline(year):
    period = (datetime(year, 1, 1, tzinfo=VIETNAM_TIME), datetime(year + 1, 1, 1, tzinfo=VIETNAM_TIME))
    return [
        *sales_items_pipeline(period),
        {'$group': {'_id': {'$month': {'date': '$dates.created_at', 'timezone': 'Asia/Ho_Chi_Minh'}},
                    'revenue': SNAPSHOT_REVENUE}},
        {'$sort': {'_id': 1}},
    ]


def revenue_pipeline(period: SalesPeriod | None):
    return [
        *sales_items_pipeline(period),
        {'$group': {'_id': None, 'value': SNAPSHOT_REVENUE}},
    ]


def category_pipeline(period: SalesPeriod | None = None):
    return [
        *sales_items_pipeline(period),
        {'$group': {'_id': {'$ifNull': ['$items.category.name', 'Chưa phân loại (đơn cũ)']},
                    'revenue': SNAPSHOT_REVENUE, 'quantity': {'$sum': '$items.quantity'}}},
        {'$sort': {'revenue': -1}},
        {'$project': {'_id': 0, 'name': '$_id', 'revenue': 1, 'quantity': 1}},
    ]


def top_selling_pipeline(period: SalesPeriod | None, limit: int):
    return [
        *sales_items_pipeline(period),
        {'$group': {'_id': '$items.sku', 'sku': {'$first': '$items.sku'}, 'name': {'$first': '$items.name'},
                    'total_quantity_sold': {'$sum': '$items.quantity'}, 'total_revenue': SNAPSHOT_REVENUE}},
        {'$sort': {'total_quantity_sold': -1, '_id': 1}}, {'$limit': limit}, {'$project': {'_id': 0}},
    ]


PeriodQuery = Annotated[SalesPeriod | None, Depends(sales_period)]


@router.get('/overview')
async def get_analytics_overview(period: PeriodQuery = None):
    db = get_database()
    if period is not None:
        await require_bson_order_dates(db.orders)
    rev = await db.orders.aggregate(revenue_pipeline(period)).to_list(1)
    return {'total_revenue': rev[0]['value'] if rev else 0,
            'total_orders': await db.orders.count_documents({}),
            'new_orders': await db.orders.count_documents({'status': 'Chờ xác nhận'}),
            'total_products': await db.products.count_documents({}),
            'total_users': await db.users.count_documents({}),
            'low_stock_count': await db.products.count_documents({'$expr': {'$lte': ['$stock', {'$ifNull': ['$min_stock_alert', 5]}]}})}


@router.get('/monthly-revenue')
async def monthly_revenue(year: int = Query(datetime.now(VIETNAM_TIME).year, ge=2000, le=2100)):
    db = get_database()
    await require_bson_order_dates(db.orders)
    rows = await db.orders.aggregate(monthly_pipeline(year)).to_list(12)
    by_month = {r['_id']: r['revenue'] for r in rows}
    return [{'month': f'{year}-{m:02}', 'revenue': by_month.get(m, 0)} for m in range(1, 13)]


@router.get('/category-revenue')
async def category_revenue(period: PeriodQuery = None):
    orders = get_database().orders
    if period is not None:
        await require_bson_order_dates(orders)
    return await orders.aggregate(category_pipeline(period)).to_list(None)


@router.get('/top-selling-products')
async def get_top_selling_products(limit: Annotated[int, Query(ge=1, le=100)] = 10, period: PeriodQuery = None):
    orders = get_database().orders
    if period is not None:
        await require_bson_order_dates(orders)
    return await orders.aggregate(top_selling_pipeline(period, limit)).to_list(limit)


@router.get('/low-stock-alert')
async def get_low_stock_products():
    return await get_database().products.find({'$expr': {'$lte': ['$stock', {'$ifNull': ['$min_stock_alert', 5]}]}}, {'_id': 0}).sort('stock', 1).to_list(100)


@router.get('/revenue-by-status')
async def get_revenue_by_status():
    return await get_database().orders.aggregate([
        {'$group': {'_id': '$status', 'count': {'$sum': 1}, 'total_amount': {'$sum': '$total_amount'}}},
        {'$project': {'_id': 0, 'status': '$_id', 'count': 1, 'total_amount': 1}}, {'$sort': {'status': 1}}
    ]).to_list(10)


@router.get('/category-distribution')
async def get_category_distribution():
    return await get_database().products.aggregate([
        {'$group': {'_id': '$category.name', 'product_count': {'$sum': 1}, 'total_stock': {'$sum': '$stock'}}},
        {'$project': {'_id': 0, 'category_name': '$_id', 'product_count': 1, 'total_stock': 1}}
    ]).to_list(50)
