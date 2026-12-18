import asyncio
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorClient

from app.main import app
from app.models.user import UserResponse
from app.routers import admin, products
from app.routers.auth import require_user
from database.price_history_schema import PRODUCT_PRICE_HISTORY_SCHEMA, PRICE_HISTORY_INDEX, PRICE_HISTORY_INDEX_NAME
from tests.test_inventory_api import AsgiClient


@unittest.skipUnless(os.getenv('TEST_MONGODB_URI'), 'TEST_MONGODB_URI is required for price history transactions')
class ProductPriceHistoryMongoTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        client = AsyncIOMotorClient(os.environ['TEST_MONGODB_URI'], serverSelectionTimeoutMS=5000)
        name = 'price_history_test_' + uuid4().hex
        self.addCleanup(client.close)
        self.addAsyncCleanup(client.drop_database, name)
        self.db = client[name]
        self.history = await self.db.create_collection('product_price_history', validator=PRODUCT_PRICE_HISTORY_SCHEMA)
        await self.history.create_index(PRICE_HISTORY_INDEX, name=PRICE_HISTORY_INDEX_NAME)
        self.product = {'sku': 'PRICE-CPU', 'name': 'Demo CPU', 'price': 100, 'description': 'Original',
                        'category': {'id': 'LSP01', 'name': 'CPU'}, 'brand': {'id': 'TEST', 'name': 'Demo'}}
        await self.db.products.insert_one({**self.product, 'stock': 10})
        self.enterContext(patch.object(admin, 'get_database', return_value=self.db))
        self.enterContext(patch.object(products, 'get_database', return_value=self.db))
        user = UserResponse(id=str(ObjectId()), username='demo_admin', email='admin@example.com', role='admin')
        self.enterContext(patch.dict(app.dependency_overrides, {require_user: lambda: user}))
        self.client = AsgiClient()

    async def edit(self, **updates):
        return await self.client.request('PUT', '/api/v1/admin/products/PRICE-CPU', json=self.product | updates)

    async def update_price(self, price):
        response = await self.edit(price=price)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['price'], price)

    async def test_change_and_repeat_preserve_order_snapshot(self):
        order = {'order_code': 'SAVED', 'items': [{'sku': 'PRICE-CPU', 'unit_price': 100, 'quantity': 1}]}
        await self.db.orders.insert_one(order)
        await self.update_price(150)

        response = await self.edit(price=150, description='Updated description')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['description'], 'Updated description')
        without_price = {key: value for key, value in self.product.items() if key != 'price'}
        response = await self.client.request('PUT', '/api/v1/admin/products/PRICE-CPU', json=without_price)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['price'], 150)
        self.assertEqual((await self.edit(price=None)).status_code, 422)

        rows = await self.history.find().to_list(None)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]['sku'], rows[0]['old_price'], rows[0]['new_price']), ('PRICE-CPU', 100, 150))
        self.assertIsInstance(rows[0]['changed_at'], datetime)
        self.assertEqual(await self.db.orders.find_one({'order_code': 'SAVED'}), order)

    async def test_concurrent_updates_form_a_chain_and_same_price_is_recorded_once(self):
        await asyncio.gather(*(self.update_price(price) for price in (120, 140, 170)))
        records = await self.history.find().to_list(None)
        self.assertEqual(len(records), 3)
        next_price = {row['old_price']: row['new_price'] for row in records}
        current = 100
        seen = set()
        for _ in records:
            current = next_price[current]
            seen.add(current)
        self.assertEqual(seen, {120, 140, 170})
        self.assertEqual((await self.db.products.find_one({'sku': 'PRICE-CPU'}))['price'], current)

        await asyncio.gather(self.update_price(200), self.update_price(200))
        latest = await self.history.find({'new_price': 200}).to_list(None)
        self.assertEqual(len(latest), 1)
        self.assertEqual(latest[0]['old_price'], current)

    async def test_history_write_failure_rolls_back_price_and_metadata(self):
        await self.update_price(150)
        await self.db.command('collMod', 'product_price_history', validator={
            '$and': [PRODUCT_PRICE_HISTORY_SCHEMA, {'new_price': {'$ne': 180}}],
        })
        before = await self.db.products.find_one({'sku': 'PRICE-CPU'})
        response = await self.edit(price=180, description='Must roll back')
        self.assertEqual(response.status_code, 500)
        self.assertIn('Không thể lưu thay đổi giá', response.json()['detail'])
        self.assertEqual(await self.db.products.find_one({'sku': 'PRICE-CPU'}), before)
        self.assertEqual(await self.history.count_documents({}), 1)
        await self.update_price(190)
        self.assertEqual((await self.history.find_one({'new_price': 190}))['old_price'], 150)

    async def test_public_history_is_empty_or_returns_20_sorted_changes_for_one_sku(self):
        path = '/api/v1/products/PRICE-CPU/price-history'
        self.assertEqual((await self.client.get(path)).json(), [])
        self.assertEqual((await self.client.get('/api/v1/products/MISSING/price-history')).status_code, 404)

        timestamp = datetime(2026, 12, 18, 0, tzinfo=timezone.utc)
        docs = [{'_id': ObjectId(), 'sku': 'PRICE-CPU', 'old_price': 100 + i, 'new_price': 101 + i,
                 'changed_at': timestamp} for i in range(23)]
        older = {**docs[-1], '_id': ObjectId(), 'changed_at': timestamp - timedelta(days=1)}
        unrelated = {**docs[-1], '_id': ObjectId(), 'sku': 'OTHER', 'changed_at': timestamp + timedelta(days=1)}
        await self.history.insert_many([*reversed(docs), older, unrelated])

        response = await self.client.get(path)
        self.assertEqual(response.status_code, 200, response.text)
        rows = response.json()
        self.assertEqual(len(rows), 20)
        self.assertEqual([row['id'] for row in rows], [str(doc['_id']) for doc in docs[-1:2:-1]])
        self.assertTrue(all(row['sku'] == 'PRICE-CPU' for row in rows))
        self.assertEqual(datetime.fromisoformat(rows[0]['changed_at']), timestamp)
