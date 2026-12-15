"""Standalone MongoDB validator and indexes for the append-only inventory ledger."""


def text(minimum=1, maximum=100, pattern=None):
    schema = {'bsonType': 'string', 'minLength': minimum, 'maxLength': maximum}
    if pattern:
        schema['pattern'] = pattern
    return schema


INVENTORY_MOVEMENT_SCHEMA = {
    '$and': [
        {'$jsonSchema': {
            'bsonType': 'object',
            'additionalProperties': False,
            'required': ['movement_id', 'sku', 'quantity_delta', 'movement_type', 'actor_id',
                         'reason', 'request_id', 'order_code', 'created_at'],
            'properties': {
                '_id': {'bsonType': 'objectId'},
                'movement_id': text(35, 35, r'^IM_[a-f0-9]{32}$'),
                'sku': text(1, 64, r'^[a-zA-Z0-9_-]+$'),
                'quantity_delta': {'bsonType': 'int', 'minimum': -(2**31 - 1), 'maximum': 2**31 - 1},
                'movement_type': {'enum': ['opening', 'receipt', 'adjustment', 'sale', 'cancellation']},
                'actor_id': text(pattern=r'\S'),
                'reason': text(1, 500, r'\S'),
                'request_id': text(8, 100, r'^[a-zA-Z0-9_-]+$'),
                'order_code': {'bsonType': ['string', 'null'], 'minLength': 1, 'maxLength': 100, 'pattern': r'\S'},
                'created_at': {'bsonType': 'date'},
            },
        }},
        {'$or': [
            {'movement_type': {'$in': ['opening', 'receipt']}, 'quantity_delta': {'$gt': 0}, 'order_code': {'$type': 'null'}},
            {'movement_type': 'adjustment', 'quantity_delta': {'$ne': 0}, 'order_code': {'$type': 'null'}},
            {'movement_type': 'sale', 'quantity_delta': {'$lt': 0}, 'order_code': {'$type': 'string'}},
            {'movement_type': 'cancellation', 'quantity_delta': {'$gt': 0}, 'order_code': {'$type': 'string'}},
        ]},
    ]
}


def create_inventory_indexes(db):
    ledger = db['inventory_movements']
    ledger.create_index([('movement_id', 1)], unique=True, name='idx_unique_movement_id')
    # Manual endpoints are single-SKU operations: a reused request cannot change SKU/type.
    ledger.create_index([('actor_id', 1), ('request_id', 1)], unique=True,
                        partialFilterExpression={'$or': [{'movement_type': 'receipt'}, {'movement_type': 'adjustment'}]},
                        name='idx_unique_inventory_manual_request')
    ledger.create_index([('actor_id', 1), ('request_id', 1), ('sku', 1), ('movement_type', 1)],
                        unique=True, name='idx_unique_inventory_request_line')
    # Separate partial indexes avoid relying on server-specific $in support in partial filters.
    for kind in ('sale', 'cancellation'):
        ledger.create_index([('order_code', 1), ('sku', 1)], unique=True,
                            partialFilterExpression={'movement_type': kind},
                            name='idx_unique_inventory_' + kind)
    ledger.create_index([('sku', 1)], unique=True,
                        partialFilterExpression={'movement_type': 'opening'},
                        name='idx_unique_inventory_opening')
    ledger.create_index([('sku', 1), ('created_at', -1), ('movement_id', 1)], name='idx_inventory_sku_date')
    ledger.create_index([('created_at', -1), ('movement_id', 1)], name='idx_inventory_date')
