import asyncio
import copy
from functools import wraps
import os
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from urllib.parse import urlencode

from bson import ObjectId
from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo.errors import OperationFailure, DuplicateKeyError
from pydantic import ValidationError

from app.main import app
from app.models.inventory import InventoryMovement, MAX_QUANTITY, ReceiptRequest, AdjustmentRequest, InventoryResult
from app.models.user import UserResponse
from app.routers.auth import require_user
from app.routers.auth import require_admin, check_origin
from app.routers import inventory
from app.services.inventory import apply_manual_movement
from database.inventory_schema import INVENTORY_MOVEMENT_SCHEMA, create_inventory_indexes


def movement(**patches):
    return InventoryMovement(**(dict(sku='SP01', quantity_delta=3, movement_type='receipt',
                                    actor_id='admin', reason='Nhap hang', request_id='request_0001') | patches))


class FakeDatabase:
    """Transactional test double; does not prove MongoDB concurrency semantics."""
    def __init__(self):
        self.product = {'_id': ObjectId(), 'sku': 'SP01', 'stock': 10, 'inventory_ledger_version': 1}
        self.documents = []
        self.fail_insert = False
        self.indexes = {n: {'unique': True} for n in ('idx_unique_inventory_manual_request', 'idx_unique_movement_id', 'idx_unique_inventory_opening', 'idx_unique_inventory_sale', 'idx_unique_inventory_cancellation')}
        self.inventory_movements = SimpleNamespace(
            index_information=AsyncMock(side_effect=lambda: self.indexes),
            find_one=AsyncMock(side_effect=self.find_movement), insert_one=AsyncMock(side_effect=self.insert))
        self.inventory_movements.with_options = lambda **kw: self.inventory_movements
        self.products = SimpleNamespace(find_one=AsyncMock(side_effect=lambda *a, **kw: copy.deepcopy(self.product)),
                                        update_one=AsyncMock(side_effect=self.update))
        db = self
        class Session:
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            async def with_transaction(self, callback, **kwargs):
                snapshot = copy.deepcopy((db.product, db.documents))
                try: return await callback(self)
                except Exception:
                    db.product, db.documents = snapshot
                    raise
        self.client = SimpleNamespace(start_session=AsyncMock(return_value=Session()))

    async def find_movement(self, query, *args, **kwargs):
        return next((copy.deepcopy(d) for d in self.documents
                     if d['actor_id'] == query['actor_id'] and d['request_id'] == query['request_id']), None)

    async def insert(self, doc, **kwargs):
        if self.fail_insert: raise RuntimeError('simulated insertion failure')
        self.documents.append(copy.deepcopy(doc))

    async def update(self, query, update, **kwargs):
        if self.product['stock'] != query['stock']: return SimpleNamespace(modified_count=0)
        self.product['stock'] += update['$inc']['stock']
        return SimpleNamespace(modified_count=1)


def immediate_test(fn):
    """Run async mocks with no external I/O; no socket-based event loop needed."""
    @wraps(fn)
    def run(self):
        coroutine = fn(self)
        try:
            coroutine.send(None)
        except StopIteration:
            return
        finally:
            coroutine.close()
        raise AssertionError('Unexpected pending external IO')
    return run


class InventoryServiceTests(unittest.TestCase):
    @immediate_test
    async def test_duplicate_key_race_replays_winning_movement(self):
        db = FakeDatabase()
        winning = movement().model_dump()
        db.inventory_movements.find_one.side_effect = [None, winning]
        db.inventory_movements.insert_one.side_effect = DuplicateKeyError('race')
        result = await apply_manual_movement(db, movement())
        self.assertTrue(result['replayed'])
        self.assertEqual(result['movement']['movement_id'], winning['movement_id'])
        self.assertEqual(db.product['stock'], 10)  # failed transaction was rolled back by the double

    @immediate_test
    async def test_receipt_retry_and_conflicting_payload(self):
        db = FakeDatabase()
        first = await apply_manual_movement(db, movement())
        retry = await apply_manual_movement(db, movement())
        self.assertEqual(first['current_stock'], 13)
        self.assertTrue(retry['replayed'])
        self.assertEqual(first['movement']['movement_id'], retry['movement']['movement_id'])
        self.assertEqual(len(db.documents), 1)
        for change in [dict(quantity_delta=4), dict(reason='Other'), dict(sku='SP02'),
                       dict(movement_type='adjustment')]:
            with self.assertRaises(HTTPException) as e:
                await apply_manual_movement(db, movement(**change))
            self.assertEqual(e.exception.status_code, 409)
        self.assertEqual(db.product['stock'], 13)

    @immediate_test
    async def test_negative_adjustment_and_stock_limits(self):
        db = FakeDatabase()
        result = await apply_manual_movement(db, movement(movement_type='adjustment', quantity_delta=-10))
        self.assertEqual(result['current_stock'], 0)
        for delta in [-1, MAX_QUANTITY]:
            db.product['stock'] = 1 if delta > 0 else 0
            with self.assertRaises(HTTPException) as e:
                await apply_manual_movement(db, movement(movement_type='adjustment', quantity_delta=delta,
                                                         request_id='request_new'))
            self.assertEqual(e.exception.status_code, 409)

    @immediate_test
    async def test_failure_rolls_back(self):
        db = FakeDatabase()
        db.fail_insert = True
        with self.assertRaises(RuntimeError): await apply_manual_movement(db, movement())
        self.assertEqual(db.product['stock'], 10)
        self.assertEqual(db.documents, [])

    @immediate_test
    async def test_missing_product_and_missing_indexes(self):
        db = FakeDatabase()
        db.product = None
        with self.assertRaises(HTTPException) as e: await apply_manual_movement(db, movement())
        self.assertEqual(e.exception.status_code, 404)
        db.indexes = {}
        with self.assertRaises(HTTPException) as e: await apply_manual_movement(db, movement())
        self.assertEqual(e.exception.status_code, 503)

    @immediate_test
    async def test_standalone_error_is_actionable(self):
        db = FakeDatabase()
        db.client.start_session.side_effect = OperationFailure('standalone', code=20)
        with self.assertRaises(HTTPException) as e: await apply_manual_movement(db, movement())
        self.assertEqual(e.exception.status_code, 503)


class InventoryRouteContractTests(unittest.TestCase):
    def test_all_routes_have_admin_and_origin_dependencies(self):
        self.assertIn('/admin/inventory/audit', {route.path for route in inventory.router.routes})
        for route in inventory.router.routes:
            calls = {d.call for d in route.dependant.dependencies}
            self.assertTrue({require_admin, check_origin} <= calls)
        customer = UserResponse(username='buyer', email='buyer@example.com', role='customer')
        with self.assertRaises(HTTPException) as e: require_admin(customer)
        self.assertEqual(e.exception.status_code, 403)

    def test_request_rejects_forged_fields_and_invalid_quantities(self):
        base = {'sku': 'SP01', 'quantity': 3, 'reason': 'Nhap hang', 'request_id': 'request_0001'}
        for changes in [{'quantity': True}, {'quantity': 1.5}, {'quantity': 0},
                        {'actor_id': 'forged'}, {'created_at': '2026-12-07'}, {'reason': ' '}]:
            with self.assertRaises(ValidationError): ReceiptRequest(**(base | changes))
        for invalid in [0, True, 1.5, '2']:
            with self.assertRaises(ValidationError):
                AdjustmentRequest(sku='SP01', quantity_delta=invalid, reason='x', request_id='request_0002')

    @immediate_test
    async def test_receipt_and_adjustment_use_server_actor(self):
        db = FakeDatabase()
        user = UserResponse(id='trusted-admin', username='admin', email='admin@example.com', role='admin')
        with patch.object(inventory, 'get_database', return_value=db):
            result = await inventory.receipt(ReceiptRequest(sku='SP01', quantity=3, reason='x', request_id='request_0001'), user)
            serialized = InventoryResult.model_validate(result).model_dump(mode='json')
            self.assertEqual(serialized['movement']['actor_id'], user.id)
            self.assertIsInstance(serialized['movement']['created_at'], str)
            result = await inventory.adjustment(AdjustmentRequest(sku='SP01', quantity_delta=-2, reason='x', request_id='request_0002'), user)
            self.assertEqual(result['current_stock'], 11)

    @immediate_test
    async def test_history_filter_pagination_and_dates(self):
        stages = []
        ledger = SimpleNamespace()
        ledger.with_options = lambda **kw: ledger
        def aggregate(pipeline):
            stages.extend(pipeline)
            return SimpleNamespace(to_list=AsyncMock(return_value=[{'items': [], 'count': [{'total': 4}]}]))
        ledger.aggregate = aggregate
        date = datetime(2026, 12, 7, tzinfo=timezone.utc)
        with patch.object(inventory, 'get_database', return_value=SimpleNamespace(inventory_movements=ledger)):
            result = await inventory.history('SP01', 'receipt', date, None, 5, 20)
            self.assertEqual(result, {'items': [], 'total': 4})
            self.assertEqual(stages[0]['$match'], {'sku': 'SP01', 'movement_type': 'receipt', 'created_at': {'$gte': date}})
            self.assertEqual(stages[-1]['$facet']['items'][0], {'$skip': 20})
            for start, end in [(date.replace(tzinfo=None), None), (date, date)]:
                with self.assertRaises(HTTPException) as e:
                    await inventory.history(None, None, start, end, 5, 0)
                self.assertEqual(e.exception.status_code, 422)


class InventoryApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.admin = UserResponse(id=str(ObjectId()), username='admin', email='admin@example.com', role='admin')
        self.client = AsgiClient()
        self.addCleanup(app.dependency_overrides.clear)

    async def test_auth_and_origin(self):
        self.assertEqual((await self.client.get('/api/v1/admin/inventory/movements')).status_code, 401)
        self.assertEqual((await self.client.get('/api/v1/admin/inventory/audit')).status_code, 401)
        app.dependency_overrides[require_user] = lambda: self.admin.model_copy(update={'role': 'customer'})
        self.assertEqual((await self.client.get('/api/v1/admin/inventory/movements')).status_code, 403)
        self.assertEqual((await self.client.get('/api/v1/admin/inventory/audit')).status_code, 403)
        app.dependency_overrides[require_user] = lambda: self.admin
        self.assertEqual((await self.client.post('/api/v1/admin/inventory/receipts',
                         headers={'Origin': 'https://invalid.example'}, json={})).status_code, 403)

    async def test_validation_actor_and_serialization(self):
        app.dependency_overrides[require_user] = lambda: self.admin
        db = FakeDatabase()
        body = {'sku': 'SP01', 'quantity': 3, 'reason': 'Nhap hang', 'request_id': 'request_0001'}
        with patch.object(inventory, 'get_database', return_value=db):
            for bad in [body | {'quantity': True}, body | {'quantity': 1.5}, body | {'quantity': 0},
                        body | {'actor_id': 'forged'}, body | {'reason': ' '}]:
                self.assertEqual((await self.client.post('/api/v1/admin/inventory/receipts', json=bad)).status_code, 422)
            response = await self.client.post('/api/v1/admin/inventory/receipts', json=body)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['movement']['actor_id'], self.admin.id)
            self.assertIsInstance(response.json()['movement']['created_at'], str)
            retry = await self.client.post('/api/v1/admin/inventory/receipts', json=body)
            self.assertTrue(retry.json()['replayed'])
            self.assertEqual((await self.client.post('/api/v1/admin/inventory/adjustments',
                             json={'sku': 'SP01', 'quantity_delta': 0, 'reason': 'x', 'request_id': 'request_0002'})).status_code, 422)

    async def test_history_filters_and_empty_page(self):
        app.dependency_overrides[require_user] = lambda: self.admin
        pipeline = []
        ledger = SimpleNamespace()
        ledger.with_options = lambda **kw: ledger
        def aggregate(stages):
            pipeline.extend(stages)
            return SimpleNamespace(to_list=AsyncMock(return_value=[{'items': [], 'count': [{'total': 4}]}]))
        ledger.aggregate = aggregate
        with patch.object(inventory, 'get_database', return_value=SimpleNamespace(inventory_movements=ledger)):
            response = await self.client.get('/api/v1/admin/inventory/movements', params={
                'sku': 'SP01', 'type': 'receipt', 'from': '2026-12-07T00:00:00Z',
                'to': '2026-12-08T00:00:00Z', 'skip': 20, 'limit': 5})
            self.assertEqual(response.json(), {'items': [], 'total': 4})
            self.assertEqual(pipeline[0]['$match']['movement_type'], 'receipt')
            self.assertEqual(pipeline[-1]['$facet']['items'][0], {'$skip': 20})
            for params in [{'from': '2026-12-07T00:00:00'}, {'limit': 101}, {'type': 'bad'},
                           {'from': '2026-12-08T00:00:00Z', 'to': '2026-12-07T00:00:00Z'}]:
                self.assertEqual((await self.client.get('/api/v1/admin/inventory/movements', params=params)).status_code, 422)


class AsgiClient:
    """Exercise the real ASGI routing/dependency/serialization without HTTP dependencies."""
    async def get(self, path, **kwargs): return await self.request('GET', path, **kwargs)
    async def post(self, path, **kwargs): return await self.request('POST', path, **kwargs)
    async def request(self, method, path, params=None, json=None, headers=None):
        import json as json_module
        body = json_module.dumps(json).encode() if json is not None else b''
        scope = {'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1',
                 'method': method, 'scheme': 'http', 'path': path, 'raw_path': path.encode(),
                 'root_path': '', 'query_string': urlencode(params or {}).encode(),
                 'server': ('testserver', 80), 'client': ('127.0.0.1', 1234),
                 'headers': [(b'host', b'testserver'), (b'content-type', b'application/json')] +
                            [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]}
        sent = []
        consumed = False
        async def receive():
            nonlocal consumed
            if not consumed:
                consumed = True
                return {'type': 'http.request', 'body': body, 'more_body': False}
            await asyncio.Event().wait()
        async def send(message): sent.append(message)
        await asyncio.wait_for(app(scope, receive, send), timeout=5)
        data = b''.join(m.get('body', b'') for m in sent if m['type'] == 'http.response.body')
        start = next(m for m in sent if m['type'] == 'http.response.start')
        return SimpleNamespace(status_code=start['status'], headers=dict(start['headers']),
                               text=data.decode(), json=lambda: json_module.loads(data))


@unittest.skipUnless(os.getenv('TEST_MONGODB_URI'), 'TEST_MONGODB_URI required for transaction checks')
class InventoryTransactionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = AsyncIOMotorClient(os.environ['TEST_MONGODB_URI'], serverSelectionTimeoutMS=5000)
        name = 'inventory_api_test_' + uuid4().hex
        self.db = self.client[name]
        self.addCleanup(self.client.close)
        self.addAsyncCleanup(self.client.drop_database, name)
        await self.db.create_collection('inventory_movements', validator=INVENTORY_MOVEMENT_SCHEMA)
        # Shared synchronous index setup, executed away from the event loop.
        from pymongo import MongoClient
        def setup():
            with MongoClient(os.environ['TEST_MONGODB_URI']) as client: create_inventory_indexes(client[name])
        await asyncio.to_thread(setup)
        await self.db.products.insert_one({'sku': 'SP01', 'stock': 10, 'inventory_ledger_version': 1})

    async def test_concurrent_retries_and_decrements(self):
        results = await asyncio.gather(*(apply_manual_movement(self.db, movement()) for _ in range(2)))
        self.assertEqual(results[0]['movement']['movement_id'], results[1]['movement']['movement_id'])
        self.assertEqual((await self.db.products.find_one({'sku': 'SP01'}))['stock'], 13)
        results = await asyncio.gather(*(apply_manual_movement(self.db, movement(
            movement_type='adjustment', quantity_delta=-10, request_id='decrease_' + str(i))) for i in range(2)),
            return_exceptions=True)
        self.assertEqual(sum(isinstance(r, HTTPException) and r.status_code == 409 for r in results), 1)
        self.assertEqual((await self.db.products.find_one({'sku': 'SP01'}))['stock'], 3)
        self.assertEqual(await self.db.inventory_movements.count_documents({}), 2)

    async def test_validator_failure_rolls_back_stock(self):
        # Stronger test-only validator rejects the insert after stock has been updated.
        await self.db.command({'collMod': 'inventory_movements', 'validator': {
            '$and': [INVENTORY_MOVEMENT_SCHEMA, {'reason': {'$ne': 'Nhap hang'}}]}})
        with self.assertRaises(OperationFailure): await apply_manual_movement(self.db, movement())
        self.assertEqual((await self.db.products.find_one({'sku': 'SP01'}))['stock'], 10)
        self.assertEqual(await self.db.inventory_movements.count_documents({}), 0)
