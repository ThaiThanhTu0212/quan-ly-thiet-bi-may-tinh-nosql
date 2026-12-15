"""Versioned date validation: old records remain migratable; new v2 writes require BSON Date."""
from copy import deepcopy


def versioned_order_schema(legacy_schema):
    old = deepcopy(legacy_schema)
    old['$jsonSchema']['properties']['schema_version'] = {'bsonType': 'int', 'minimum': 1}
    old['$jsonSchema']['properties']['dates']['properties']['cancelled_at'] = {'bsonType': ['string', 'date', 'null']}
    return {'$and': [old, {'$or': [
        {'schema_version': {'$ne': 2}},
        {'$jsonSchema': {'bsonType': 'object', 'required': ['dates'], 'properties': {
            'dates': {'bsonType': 'object', 'required': ['created_at'], 'properties': {
                'created_at': {'bsonType': 'date'},
                **{key: {'bsonType': ['date', 'null']} for key in ('paid_at', 'estimated_delivery', 'cancelled_at')},
            }}
        }}},
    ]}]}
