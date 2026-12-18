"""MongoDB validator and query order for product price history."""

PRICE_HISTORY_SORT = [('changed_at', -1), ('_id', -1)]
PRICE_HISTORY_INDEX = [('sku', 1), *PRICE_HISTORY_SORT]
PRICE_HISTORY_INDEX_NAME = 'idx_product_price_history_sku_date'

PRODUCT_PRICE_HISTORY_SCHEMA = {
    '$jsonSchema': {
        'bsonType': 'object',
        'required': ['sku', 'old_price', 'new_price', 'changed_at'],
        'properties': {
            'sku': {'bsonType': 'string', 'minLength': 1, 'maxLength': 64},
            'old_price': {'bsonType': ['int', 'long', 'double', 'decimal'], 'minimum': 0},
            'new_price': {'bsonType': ['int', 'long', 'double', 'decimal'], 'minimum': 0},
            'changed_at': {'bsonType': 'date'},
        },
    },
}
