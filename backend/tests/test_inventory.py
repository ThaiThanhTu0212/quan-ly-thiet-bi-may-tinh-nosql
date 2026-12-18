import copy
import unittest
from datetime import datetime, timezone, timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from bson import ObjectId
from fastapi import HTTPException

from app.routers import admin, orders, analytics
from app.models.order import OrderCreateRequest, OrderDates
from app.models.user import UserResponse
from app.services.inventory import ensure_opening_balance, record_order_movement, apply_manual_movement, movement_document
from app.services.inventory_audit import read_inventory_audit
from app.models.inventory import InventoryMovement
from app.services.order_dates import parse_order_date, date_migration_plan
from scripts.migrate_order_dates import audit_documents, migrate
from scripts.restore_order_dates import restore
from tests.inventory_memory import MemoryDatabase
from tests.test_inventory_api import immediate_test
from tests.test_inventory_api import AsgiClient
from app.main import app
from app.routers.auth import require_user


class InventoryIntegrationLogicTests(unittest.TestCase):
    def setUp(self):
        self.db = MemoryDatabase()
        self.admin = UserResponse(id=str(ObjectId()), username='admin', email='admin@example.com', role='admin')
        self.buyer = UserResponse(id=str(ObjectId()), username='buyer', email='buyer@example.com')
        self.product = dict(sku='DEMO', name='Demo CPU', category={'id': 'LSP01', 'name': 'CPU'},
                            brand={'id': 'B', 'name': 'Brand'}, price=100, stock=10, specs={'socket': 'AM5'})
        self.address = dict(full_name='Buyer', phone='0901234567', street='Street', province='P', district='D', ward='W')
        self.db.data['locations'] = [{'province_name': 'P', 'districts': [{'district_name': 'D', 'wards': [{'ward_name': 'W'}]}]}]
        self.db.data['users'] = [{'_id': ObjectId(self.buyer.id), 'cart': [{'sku': 'DEMO', 'quantity': 2}]}]
        self.patchers = [patch.object(router, 'get_database', return_value=self.db) for router in (orders, admin)]
        for p in self.patchers: p.start(); self.addCleanup(p.stop)

    def payload(self):
        return OrderCreateRequest(request_id='checkout_0001', shipping_address=self.address,
                                  items=[{'sku': 'DEMO', 'quantity': 2}], expected_total=200)

    @immediate_test
    async def test_first_receipt_is_recorded_after_legacy_cutover(self):
        await self.db.products.insert_one(copy.deepcopy(self.product))
        created_at = datetime.now(timezone.utc)
        await self.db.inventory_movements.insert_one(movement_document(
            sku='DEMO', movement_type='receipt', quantity_delta=2, actor_id=self.admin.id,
            reason='Legacy movement', request_id='legacy_receipt_1', created_at=created_at,
        ))
        request = InventoryMovement(
            sku='DEMO', movement_type='receipt', quantity_delta=3, actor_id=self.admin.id,
            reason='New receipt', request_id='new_receipt_001', created_at=created_at - timedelta(seconds=1),
        )
        result = await apply_manual_movement(self.db, request)
        product = await self.db.products.find_one({'sku': 'DEMO'})
        baseline = product['inventory_baseline_at']
        self.assertGreaterEqual(baseline, created_at + timedelta(milliseconds=1))
        self.assertGreaterEqual(result['movement']['created_at'], baseline)
        self.assertEqual(sum(row['quantity_delta'] for row in self.db.data['inventory_movements']
                             if row['created_at'] >= baseline), product['stock'])

    @immediate_test
    async def test_create_purchase_cancel_retry_and_snapshot(self):
        create = admin.ProductCreate(**self.product, request_id='create_0001')
        await admin.create_product(create, self.admin)
        await admin.create_product(create, self.admin)
        self.assertEqual(len(self.db.data['inventory_movements']), 1)
        order = await orders.create_order(self.payload(), self.buyer)
        retry = await orders.create_order(self.payload(), self.buyer)
        self.assertEqual(order['order_code'], retry['order_code'])
        self.assertEqual(self.db.data['products'][0]['stock'], 8)
        self.assertIsInstance(order['dates']['created_at'], datetime)
        await orders.cancel_my_order(order['order_code'], self.buyer)
        await orders.cancel_my_order(order['order_code'], self.buyer)
        await orders.update_order_status(order['order_code'], 'Đã hủy', self.admin)
        self.assertEqual(self.db.data['products'][0]['stock'], 10)
        self.assertEqual([m['movement_type'] for m in self.db.data['inventory_movements']], ['opening', 'sale', 'cancellation'])
        self.assertEqual(sum(m['quantity_delta'] for m in self.db.data['inventory_movements']), 10)
        await admin.edit_product('DEMO', admin.ProductUpdate(**(self.product | {'price': 999, 'stock': None})))
        self.assertEqual(self.db.data['orders'][0]['items'][0]['unit_price'], 100)

    @immediate_test
    async def test_admin_cancellation_and_delete_guard(self):
        await admin.create_product(admin.ProductCreate(**self.product), self.admin)
        order = await orders.create_order(self.payload(), self.buyer)
        with self.assertRaises(HTTPException) as e: await admin.delete_product('DEMO')
        self.assertEqual(e.exception.status_code, 409)
        await orders.update_order_status(order['order_code'], 'Đang giao', self.admin)
        await orders.update_order_status(order['order_code'], 'Đã hủy', self.admin)
        self.assertEqual(self.db.data['products'][0]['stock'], 10)
        self.assertEqual(self.db.data['inventory_movements'][-1]['actor_id'], self.admin.id)
        with self.assertRaises(HTTPException): await admin.delete_product('DEMO')

    @immediate_test
    async def test_stock_edit_is_rejected_and_metadata_edit_preserves_sale(self):
        await admin.create_product(admin.ProductCreate(**self.product), self.admin)
        await orders.create_order(self.payload(), self.buyer)
        with self.assertRaises(HTTPException) as e:
            await admin.edit_product('DEMO', admin.ProductUpdate(**self.product))  # stale stock=10
        self.assertEqual(e.exception.status_code, 409)
        await admin.edit_product('DEMO', admin.ProductUpdate(**(self.product | {'stock': None, 'name': 'Updated'})))
        self.assertEqual(self.db.data['products'][0]['stock'], 8)

    @immediate_test
    async def test_opening_insert_failure_rolls_back_new_product(self):
        self.db.fail_on = 'inventory_movements'
        with self.assertRaises(RuntimeError): await admin.create_product(admin.ProductCreate(**self.product), self.admin)
        self.assertFalse(self.db.data.get('products'))

    @immediate_test
    async def test_sale_insert_failure_rolls_back_cart_order_stock(self):
        await admin.create_product(admin.ProductCreate(**self.product), self.admin)
        before = copy.deepcopy(self.db.data)
        self.db.fail_on = 'inventory_movements'
        with self.assertRaises(RuntimeError): await orders.create_order(self.payload(), self.buyer)
        self.assertEqual(self.db.data, before)

    @immediate_test
    async def test_order_insert_failure_rolls_back_sale_movement(self):
        await admin.create_product(admin.ProductCreate(**self.product), self.admin)
        before = copy.deepcopy(self.db.data)
        self.db.fail_on = 'orders'
        with self.assertRaises(RuntimeError): await orders.create_order(self.payload(), self.buyer)
        self.assertEqual(self.db.data, before)

    @immediate_test
    async def test_legacy_stock_gets_cutover_opening_once(self):
        await self.db.products.insert_one(copy.deepcopy(self.product))
        product = await self.db.products.find_one({'sku': 'DEMO'})
        async with await self.db.start_session() as session:
            await session.with_transaction(lambda s: ensure_opening_balance(self.db, product, s))
        product = await self.db.products.find_one({'sku': 'DEMO'})
        await ensure_opening_balance(self.db, product, None)
        self.assertEqual(len(self.db.data['inventory_movements']), 1)
        self.assertEqual(self.db.data['inventory_movements'][0]['quantity_delta'], 10)

    @immediate_test
    async def test_zero_stock_creation_and_safe_unused_delete(self):
        await admin.create_product(admin.ProductCreate(**(self.product | {'stock': 0})), self.admin)
        self.assertFalse(self.db.data.get('inventory_movements'))
        await admin.delete_product('DEMO')
        self.assertFalse(self.db.data['products'])

    @immediate_test
    async def test_legacy_order_missing_sku_blocks_cancellation(self):
        doc = {'_id': ObjectId(), 'order_code': 'OLD', 'user_id': self.buyer.id, 'status': 'Chờ xác nhận',
               'items': [{'sku': 'MISSING', 'quantity': 1}]}
        self.db.data['orders'] = [doc]
        with self.assertRaises(HTTPException) as e: await orders.cancel_my_order('OLD', self.buyer)
        self.assertEqual(e.exception.status_code, 409)
        self.assertEqual(self.db.data['orders'][0]['status'], 'Chờ xác nhận')


class OrderDateTests(unittest.TestCase):
    def test_restore_does_not_overwrite_changed_business_fields(self):
        original = {'_id': ObjectId(), 'dates': {'created_at': '2026-01-01T00:00:00Z'}, 'total_amount': 100}
        current = original | date_migration_plan(original)
        class Orders:
            def find_one(self, query): return copy.deepcopy(current)
            def update_one(self, query, changes):
                self.change = changes
                return SimpleNamespace(matched_count=1)
        db = SimpleNamespace(orders=Orders())
        self.assertEqual(restore(db, [original])['planned'], 1)
        self.assertFalse(hasattr(db.orders, 'change'))
        report = restore(db, [original], apply=True)
        self.assertEqual(report['restored'], 1)
        self.assertEqual(db.orders.change['$set']['dates'], original['dates'])
        current['total_amount'] = 999
        report = restore(db, [original], apply=True)
        self.assertEqual(report['conflicts'], [str(original['_id'])])

    def test_timezone_required_for_text_but_bson_naive_is_utc(self):
        self.assertEqual(parse_order_date('2026-01-01T00:00:00+07:00'), datetime(2025, 12, 31, 17, tzinfo=timezone.utc))
        self.assertEqual(parse_order_date(datetime(2026, 1, 1)).tzinfo, timezone.utc)
        for value in ['2026-01-01', '2026-01-01T00:00:00', 'bad', 1, '']:
            with self.assertRaises(ValueError): parse_order_date(value)

    def test_migration_idempotence_and_all_dates(self):
        doc = {'_id': ObjectId(), 'dates': {'created_at': '2025-12-31T17:00:00Z', 'paid_at': None,
               'cancelled_at': '2026-01-01T07:00:00+07:00'}}
        change = date_migration_plan(doc)
        self.assertIsNone(date_migration_plan(doc | change))
        model = OrderDates(**change['dates'])
        self.assertIsInstance(model.model_dump(mode='json')['created_at'], str)
        plans, invalid = audit_documents([doc, {'_id': ObjectId(), 'dates': {}}])
        self.assertEqual((len(plans), len(invalid)), (1, 1))

    def test_month_pipeline_matches_dates_before_group_and_vietnam_boundary(self):
        pipeline = analytics.monthly_pipeline(2026)
        bound = pipeline[0]['$match']['dates.created_at']
        self.assertEqual(bound['$gte'].astimezone(timezone.utc), datetime(2025, 12, 31, 17, tzinfo=timezone.utc))
        self.assertTrue(parse_order_date('2025-12-31T17:00:00Z') >= bound['$gte'])
        self.assertTrue(parse_order_date('2026-12-31T17:00:00Z') >= bound['$lt'])
        self.assertNotIn('$convert', str(pipeline))

    def test_dry_run_backup_and_compare_and_set_conflict(self):
        doc = {'_id': ObjectId(), 'dates': {'created_at': '2026-01-01T00:00:00Z'}, 'total_amount': 123}
        class Orders:
            def find(self, query): return [copy.deepcopy(doc)]
            def update_one(self, query, update):
                self.query = query
                return SimpleNamespace(matched_count=0)
            def count_documents(self, query): return 1
        collection = Orders(); db = SimpleNamespace(orders=collection)
        self.assertEqual(migrate(db)['planned'], 1)
        self.assertFalse(hasattr(collection, 'query'))
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'backup.jsonl'
            report = migrate(db, apply=True, backup=path)
            self.assertTrue(path.exists())
            self.assertEqual(report['conflicts'], [str(doc['_id'])])
            self.assertEqual(collection.query['dates'], doc['dates'])
            with self.assertRaises(FileExistsError): migrate(db, apply=True, backup=path)


class InventoryHttpFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_http_create_checkout_cancel_and_stale_stock(self):
        db = MemoryDatabase()
        administrator = UserResponse(id=str(ObjectId()), username='admin', email='admin@example.com', role='admin')
        buyer = UserResponse(id=str(ObjectId()), username='buyer', email='buyer@example.com')
        current_user = administrator
        async def authenticated_user(): return current_user
        app.dependency_overrides[require_user] = authenticated_user
        self.addCleanup(app.dependency_overrides.clear)
        client = AsgiClient()
        body = dict(sku='HTTP_DEMO', name='Demo', category={'id': 'CPU', 'name': 'CPU'},
                    brand={'id': 'B', 'name': 'Brand'}, stock=10, price=100,
                    request_id='http_create_0001')
        with patch.object(admin, 'get_database', return_value=db), patch.object(orders, 'get_database', return_value=db):
            response = await client.post('/api/v1/admin/products', json=body)
            self.assertEqual(response.status_code, 201, response.text)
            self.assertEqual((await client.post('/api/v1/admin/products', json=body)).status_code, 201)
            current_user = buyer
            db.data['locations'] = [{'province_name': 'P', 'districts': [{'district_name': 'D', 'wards': [{'ward_name': 'W'}]}]}]
            db.data['users'] = [{'_id': ObjectId(buyer.id), 'cart': [{'sku': 'HTTP_DEMO', 'quantity': 2}]}]
            response = await client.post('/api/v1/orders', json={
                'request_id': 'http_checkout_0001', 'expected_total': 200,
                'items': [{'sku': 'HTTP_DEMO', 'quantity': 2}],
                'shipping_address': dict(full_name='Buyer', phone='0901234567', street='Street', province='P', district='D', ward='W')})
            self.assertEqual(response.status_code, 201, response.text)
            order = response.json()
            self.assertIsInstance(order['dates']['created_at'], str)
            self.assertEqual(db.data['products'][0]['stock'], 8)
            current_user = administrator
            stale = {k: v for k, v in body.items() if k != 'request_id'}
            response = await client.request('PUT', '/api/v1/admin/products/HTTP_DEMO', json=stale)
            self.assertEqual(response.status_code, 409, response.text)
            current_user = buyer
            for _ in range(2):
                response = await client.post('/api/v1/orders/' + order['order_code'] + '/cancel')
                self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(db.data['products'][0]['stock'], 10)
            self.assertEqual([m['movement_type'] for m in db.data['inventory_movements']], ['opening', 'sale', 'cancellation'])


# Actual database checks are opt-in. They never use the project's normal database name.
import os
import asyncio
from tests import test_week2 as week2


@unittest.skipUnless(os.getenv('TEST_MONGODB_URI'), 'TEST_MONGODB_URI required for real ledger/order transactions')
class InventoryMongoFlowTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = week2.MongoDBFlowTests.asyncSetUp
    asyncTearDown = week2.MongoDBFlowTests.asyncTearDown
    payload = week2.MongoDBFlowTests.payload

    async def test_audit_compares_snapshot_and_excludes_pre_baseline_movements(self):
        created_at = datetime.now(timezone.utc)
        data = dict(sku='SP01', movement_type='receipt', quantity_delta=2, actor_id=self.buyer.id,
                    reason='Test receipt', created_at=created_at)
        await self.db.inventory_movements.insert_one(movement_document(**data, request_id='old_receipt_001'))
        before = await read_inventory_audit(self.db, 'SP01', None, 0, 20)
        self.assertEqual(before['items'][0]['status'], 'untracked')
        self.assertIsNone(before['items'][0]['expected_stock'])

        await apply_manual_movement(self.db, InventoryMovement(**data, request_id='new_receipt_001'))
        report = await read_inventory_audit(self.db, 'SP01', None, 0, 20)
        self.assertEqual(report['summary']['matched'], 1)
        self.assertEqual(report['items'][0]['difference'], 0)

        # Deliberately simulate drift in this temporary database only.
        await self.db.products.update_one({'sku': 'SP01'}, {'$inc': {'stock': 1}})
        report = await read_inventory_audit(self.db, 'SP01', 'mismatch', 0, 20)
        self.assertEqual(report['total'], 1)
        self.assertEqual(report['items'][0]['difference'], 1)
        empty = await read_inventory_audit(self.db, 'SP01', 'matched', 0, 20)
        self.assertEqual(empty['total'], 0)
        self.assertEqual(empty['summary']['mismatch'], 1)

    async def test_purchase_cancel_has_one_sale_and_one_return(self):
        before = await self.db.products.find_one({'sku': 'SP01'})
        order = await orders.create_order(self.payload(), self.buyer)
        await orders.create_order(self.payload(), self.buyer)
        await asyncio.gather(orders.cancel_my_order(order['order_code'], self.buyer),
                             orders.cancel_my_order(order['order_code'], self.buyer))
        self.assertEqual((await self.db.products.find_one({'sku': 'SP01'}))['stock'], before['stock'])
        for kind in ('sale', 'cancellation'):
            self.assertEqual(await self.db.inventory_movements.count_documents({'order_code': order['order_code'], 'movement_type': kind}), 1)
        self.assertEqual(await self.db.inventory_movements.count_documents({'sku': 'SP01', 'movement_type': 'opening'}), 1)

    async def test_ledger_insert_failure_rolls_back_checkout(self):
        from pymongo.errors import OperationFailure
        await self.db.command({'collMod': 'inventory_movements', 'validator': {'$jsonSchema': {
            'bsonType': 'object', 'required': ['forced_missing']}}})
        before = await self.db.products.find_one({'sku': 'SP01'})
        with self.assertRaises(OperationFailure): await orders.create_order(self.payload(), self.buyer)
        self.assertEqual((await self.db.products.find_one({'sku': 'SP01'}))['stock'], before['stock'])
        self.assertEqual(await self.db.orders.count_documents({}), 0)
        self.assertTrue((await self.db.users.find_one({'_id': self.buyer_id}))['cart'])

    async def test_edit_racing_purchase_does_not_restore_old_stock(self):
        before = await self.db.products.find_one({'sku': 'SP01'})
        fields = {key: before[key] for key in admin.ProductWrite.model_fields if key in before}
        fields.pop('stock')
        fields['name'] = 'Updated metadata'
        with patch.object(admin, 'get_database', return_value=self.db):
            results = await asyncio.gather(admin.edit_product('SP01', admin.ProductUpdate(**fields)),
                                           orders.create_order(self.payload(), self.buyer), return_exceptions=True)
        self.assertTrue(all(isinstance(r, dict) for r in results), results)
        self.assertEqual((await self.db.products.find_one({'sku': 'SP01'}))['stock'], before['stock'] - 1)

    async def test_creation_opening_and_delete_pending_guard(self):
        administrator = UserResponse(id=str(ObjectId()), username='admin', email='admin@example.com', role='admin')
        data = admin.ProductCreate(sku='NEW_LEDGER', name='New CPU', category={'id': 'CPU', 'name': 'CPU'},
                                  brand={'id': 'B', 'name': 'Brand'}, price=10, stock=3, request_id='new_product_0001')
        with patch.object(admin, 'get_database', return_value=self.db):
            await admin.create_product(data, administrator)
            await admin.create_product(data, administrator)
            self.assertEqual(await self.db.inventory_movements.count_documents({'sku': data.sku, 'movement_type': 'opening'}), 1)
            order = await orders.create_order(self.payload(), self.buyer)
            with self.assertRaises(HTTPException) as error: await admin.delete_product('SP01')
            self.assertEqual(error.exception.status_code, 409)
            self.assertIsNotNone(await self.db.orders.find_one({'order_code': order['order_code']}))

    async def test_delete_racing_checkout_never_loses_referenced_sku(self):
        with patch.object(admin, 'get_database', return_value=self.db):
            await asyncio.gather(admin.delete_product('SP01'), orders.create_order(self.payload(), self.buyer),
                                 return_exceptions=True)
        product = await self.db.products.find_one({'sku': 'SP01'})
        count = await self.db.orders.count_documents({})
        self.assertTrue((count == 1 and product is not None) or (count == 0 and product is None))

    async def test_v2_date_validator_rejects_text_but_keeps_legacy_migratable(self):
        from database.schema_validation import ORDER_SCHEMA
        from pymongo.errors import OperationFailure
        await self.db.command({'collMod': 'orders', 'validator': ORDER_SCHEMA, 'validationLevel': 'strict'})
        order = await orders.create_order(self.payload(), self.buyer)
        saved = await self.db.orders.find_one({'order_code': order['order_code']})
        self.assertIsInstance(saved['dates']['created_at'], datetime)
        with self.assertRaises(OperationFailure):
            await self.db.orders.update_one({'_id': saved['_id']}, {'$set': {'dates.created_at': '2026-01-01T00:00:00Z'}})
