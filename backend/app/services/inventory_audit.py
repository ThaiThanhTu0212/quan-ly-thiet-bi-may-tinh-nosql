"""Reconcile product stock against the ledger at one MongoDB snapshot."""
from bson.codec_options import CodecOptions
from pymongo.read_concern import ReadConcern

from app.models.inventory import MAX_QUANTITY, InventoryAuditStatus


def audit_pipeline(sku: str | None, status: InventoryAuditStatus | None, skip: int, limit: int) -> list[dict]:
    tracked = {'$and': [
        {'$eq': ['$inventory_ledger_version', 1]},
        {'$eq': [{'$type': '$inventory_baseline_at'}, 'date']},
    ]}
    valid_stock = {'$and': [
        {'$in': [{'$type': '$stock'}, ['int', 'long']]},
        {'$gte': ['$stock', 0]}, {'$lte': ['$stock', MAX_QUANTITY]},
    ]}
    valid_delta = {'$in': [{'$type': '$quantity_delta'}, ['int', 'long']]}
    page = [{'$match': {'status': status}}] if status else []
    return [
        *([{'$match': {'sku': sku}}] if sku else []),
        {'$project': {
            '_id': 0, 'sku': 1, 'name': 1, 'tracked': tracked,
            'baseline_at': {'$cond': [tracked, '$inventory_baseline_at', None]},
            'current_stock': {'$cond': [valid_stock, '$stock', None]},
        }},
        {'$lookup': {
            'from': 'inventory_movements', 'localField': 'sku', 'foreignField': 'sku',
            'let': {'baseline': '$baseline_at', 'tracked': '$tracked'},
            'pipeline': [
                {'$match': {'$expr': {'$and': ['$$tracked', {'$gte': ['$created_at', '$$baseline']}]}}},
                {'$group': {'_id': None, 'stock': {'$sum': '$quantity_delta'},
                            'invalid': {'$sum': {'$cond': [valid_delta, 0, 1]}}}},
            ],
            'as': 'ledger',
        }},
        {'$set': {
            'expected_stock': {'$cond': [
                {'$and': ['$tracked', {'$eq': [{'$ifNull': [{'$first': '$ledger.invalid'}, 0]}, 0]}]},
                {'$ifNull': [{'$first': '$ledger.stock'}, 0]}, None,
            ]},
        }},
        {'$set': {
            'difference': {'$subtract': ['$current_stock', '$expected_stock']},
            'status': {'$switch': {'branches': [
                {'case': {'$not': ['$tracked']}, 'then': 'untracked'},
                {'case': {'$or': [{'$eq': ['$current_stock', None]}, {'$eq': ['$expected_stock', None]}]},
                 'then': 'invalid'},
                {'case': {'$eq': ['$current_stock', '$expected_stock']}, 'then': 'matched'},
            ], 'default': 'mismatch'}},
        }},
        {'$unset': ['ledger', 'tracked']},
        {'$facet': {
            'items': [*page, {'$sort': {'sku': 1}}, {'$skip': skip}, {'$limit': limit}],
            'total': [*page, {'$count': 'count'}],
            'summary': [{'$group': {'_id': '$status', 'count': {'$sum': 1}}}],
        }},
    ]


async def read_inventory_audit(db, sku: str | None, status: InventoryAuditStatus | None, skip: int, limit: int):
    products = db.products.with_options(
        read_concern=ReadConcern('snapshot'), codec_options=CodecOptions(tz_aware=True),
    )
    rows = await products.aggregate(audit_pipeline(sku, status, skip, limit), maxTimeMS=5000).to_list(1)
    row = rows[0] if rows else {'items': [], 'total': [], 'summary': []}
    summary = dict.fromkeys(('matched', 'mismatch', 'untracked', 'invalid'), 0)
    summary.update({item['_id']: item['count'] for item in row['summary']})
    return {'items': row['items'], 'total': row['total'][0]['count'] if row['total'] else 0, 'summary': summary}
