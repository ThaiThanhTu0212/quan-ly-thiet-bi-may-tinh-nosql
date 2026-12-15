"""Model tests plus opt-in real MongoDB validator/unique-index checks."""
import os
import unittest
from datetime import datetime, timezone, timedelta
from uuid import uuid4

from bson import BSON
from pydantic import ValidationError
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError, WriteError

from app.models.inventory import InventoryMovement
from app.services.inventory import movement_document, movement_request_key, same_movement_payload
from database.inventory_schema import INVENTORY_MOVEMENT_SCHEMA, create_inventory_indexes
from database.schema_validation import COLLECTION_SCHEMAS


def values(**overrides):
    return dict(sku='SP01', quantity_delta=10, movement_type='receipt', actor_id='admin-id',
                reason='Nhap hang', request_id='request_0001', **overrides)


class InventoryModelTests(unittest.TestCase):
    def test_all_movement_types_and_directions(self):
        for kind, delta, order in [('opening', 10, None), ('receipt', 2, None),
                                   ('adjustment', -1, None), ('adjustment', 1, None),
                                   ('sale', -2, 'DH_1'), ('cancellation', 2, 'DH_1')]:
            with self.subTest(kind=kind, delta=delta):
                data = values()
                data.update(movement_type=kind, quantity_delta=delta, order_code=order)
                self.assertEqual(InventoryMovement(**data).quantity_delta, delta)

    def test_invalid_values_are_rejected(self):
        for patch in [dict(quantity_delta=0), dict(quantity_delta=True), dict(quantity_delta=1.5),
                      dict(quantity_delta='2'), dict(quantity_delta=2**31), dict(quantity_delta=-2),
                      dict(movement_type='unknown'), dict(reason='  '), dict(actor_id=' '),
                      dict(sku='$bad'), dict(request_id='short'), dict(order_code='DH_1'),
                      dict(movement_type='sale', quantity_delta=-1),
                      dict(movement_type='sale', quantity_delta=1, order_code='DH_1'),
                      dict(movement_type='cancellation', quantity_delta=-1, order_code='DH_1'),
                      dict(created_at=datetime.now()), dict(created_at='2026-12-07T00:00:00Z'),
                      dict(untrusted_field=1)]:
            with self.subTest(patch=patch), self.assertRaises(ValidationError):
                InventoryMovement(**(values() | patch))

    def test_document_preserves_bson_date_and_normalizes_utc(self):
        date = datetime(2026, 12, 7, 7, tzinfo=timezone(timedelta(hours=7)))
        doc = movement_document(**values(created_at=date))
        self.assertEqual(doc['created_at'], datetime(2026, 12, 7, tzinfo=timezone.utc))
        self.assertIsInstance(BSON.encode(doc).decode()['created_at'], datetime)
        self.assertNotEqual(doc['movement_id'], movement_document(**values())['movement_id'])

    def test_retry_compares_payload_but_ignores_generated_metadata(self):
        requested = InventoryMovement(**values())
        existing = movement_document(**values())
        self.assertTrue(same_movement_payload(existing, requested))
        for key, changed in [('quantity_delta', 11), ('reason', 'Different'), ('actor_id', 'other'),
                             ('request_id', 'request_0002'), ('sku', 'SP02'),
                             ('movement_type', 'opening'), ('order_code', 'DH_1')]:
            self.assertFalse(same_movement_payload(existing | {key: changed}, requested))
        self.assertEqual(movement_request_key(requested), {
            'actor_id': 'admin-id', 'request_id': 'request_0001', 'sku': 'SP01', 'movement_type': 'receipt'})

    def test_schema_is_registered(self):
        self.assertIs(COLLECTION_SCHEMAS['inventory_movements'], INVENTORY_MOVEMENT_SCHEMA)


@unittest.skipUnless(os.getenv('TEST_MONGODB_URI'), 'TEST_MONGODB_URI is required for real MongoDB checks')
class InventorySchemaMongoTests(unittest.TestCase):
    def setUp(self):
        self.client = MongoClient(os.environ['TEST_MONGODB_URI'], serverSelectionTimeoutMS=5000)
        name = 'inventory_model_test_' + uuid4().hex
        self.db = self.client[name]
        self.addCleanup(self.client.close)
        self.addCleanup(self.client.drop_database, name)
        self.db.create_collection('inventory_movements', validator=INVENTORY_MOVEMENT_SCHEMA,
                                  validationLevel='strict', validationAction='error')
        create_inventory_indexes(self.db)
        create_inventory_indexes(self.db)  # Applying the same setup again must be safe.
        self.ledger = self.db.inventory_movements

    def test_database_rejects_invalid_direct_writes(self):
        self.ledger.insert_one(movement_document(**values()))
        for patch in [dict(quantity_delta=0), dict(created_at='2026-12-07'), dict(quantity_delta=1.5),
                      dict(reason=' '), dict(movement_type='sale'), dict(order_code='DH_1')]:
            doc = movement_document(**values()) | patch
            with self.subTest(patch=patch), self.assertRaises(WriteError) as error:
                self.ledger.insert_one(doc)
            self.assertEqual(error.exception.code, 121)

    def test_unique_request_and_business_events(self):
        self.ledger.insert_one(movement_document(**values()))
        with self.assertRaises(DuplicateKeyError):
            self.ledger.insert_one(movement_document(**values()))
        # Manual endpoints are single-SKU: reusing a request for another SKU is blocked.
        with self.assertRaises(DuplicateKeyError):
            self.ledger.insert_one(movement_document(**(values() | {'sku': 'SP02'})))
        for kind, delta, order in [('opening', 10, None), ('sale', -1, 'DH_1'), ('cancellation', 1, 'DH_1')]:
            data = values() | dict(movement_type=kind, quantity_delta=delta, order_code=order)
            self.ledger.insert_one(movement_document(**data))
            # Different request AND actor cannot duplicate an opening/order event.
            with self.subTest(kind=kind), self.assertRaises(DuplicateKeyError):
                self.ledger.insert_one(movement_document(**(data | {'request_id': 'request_0002', 'actor_id': 'other'})))
