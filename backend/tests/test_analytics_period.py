import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4

import jwt
from fastapi import HTTPException
from motor.motor_asyncio import AsyncIOMotorClient

from app.core.config import settings
from app.routers import analytics, auth
from tests.test_inventory_api import AsgiClient


PERIOD = {'start_date': '2026-01-06', 'end_date': '2026-01-07'}
REPORTS = ('overview', 'category-revenue', 'top-selling-products')
FIRST_MIDNIGHT = datetime(2026, 1, 5, 17, tzinfo=timezone.utc)
AFTER_PERIOD = datetime(2026, 1, 7, 17, tzinfo=timezone.utc)


def order(code, created, sku, quantity, price, *, status='Đã giao', category=None):
    item = {'sku': sku, 'name': sku, 'quantity': quantity, 'unit_price': price}
    if category:
        item['category'] = {'name': category}
    return {'order_code': code, 'status': status, 'items': [item], 'total_amount': 9999,
            'dates': {'created_at': created, 'paid_at': FIRST_MIDNIGHT}}


class SalesPeriodTests(unittest.TestCase):
    def test_date_validation_and_vietnam_bounds(self):
        self.assertIsNone(analytics.sales_period())
        self.assertEqual(analytics.sales_period(**PERIOD), (FIRST_MIDNIGHT, AFTER_PERIOD))
        self.assertEqual(analytics.sales_period('2026-01-06', '2026-01-06')[1] - FIRST_MIDNIGHT, timedelta(days=1))
        for start, end in [('2026-01-07', '2026-01-06'), ('2026-02-30', '2026-03-01'),
                           ('20260106', '2026-01-06'), ('2026-1-06', '2026-01-06'),
                           ('2026-01-06', None), ('2026-01-06', '9999-12-31')]:
            with self.subTest(start=start, end=end):
                with self.assertRaises(HTTPException) as error:
                    analytics.sales_period(start, end)
                self.assertEqual(error.exception.status_code, 422)


@unittest.skipUnless(os.getenv('TEST_MONGODB_URI'), 'TEST_MONGODB_URI is required for real sales aggregation tests')
class SalesPeriodMongoTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        client = AsyncIOMotorClient(os.environ['TEST_MONGODB_URI'], serverSelectionTimeoutMS=5000)
        name = 'analytics_period_test_' + uuid4().hex
        self.addCleanup(client.close)
        self.addAsyncCleanup(client.drop_database, name)
        self.db = client[name]
        self.enterContext(patch.object(analytics, 'get_database', return_value=self.db))
        self.enterContext(patch.object(auth, 'get_database', return_value=self.db))
        self.http = AsgiClient()
        self.admin = await self.create_account('admin')

    async def create_account(self, role):
        result = await self.db.users.insert_one({'username': role, 'email': role + '@example.com', 'role': role})
        token = jwt.encode({'sub': str(result.inserted_id), 'exp': datetime.now(timezone.utc) + timedelta(minutes=5)},
                           settings.JWT_SECRET, algorithm='HS256')
        return {'Authorization': 'Bearer ' + token}

    async def report(self, name, params=None, headers=None, prefix='/api/v1/admin/analytics/'):
        return await self.http.get(prefix + name, params=params, headers=headers if headers is not None else self.admin)

    async def reports(self, params):
        results = []
        for name in REPORTS:
            response = await self.report(name, params)
            self.assertEqual(response.status_code, 200, response.text)
            results.append(response.json())
        return results

    async def test_all_reports_share_boundaries_and_snapshot_values(self):
        await self.db.orders.insert_many([
            order('at-start', FIRST_MIDNIGHT, 'CPU-A', 2, 100, category='CPU'),
            order('within', FIRST_MIDNIGHT + timedelta(hours=17), 'RAM-A', 1, 80),
            order('end-minus-ms', AFTER_PERIOD - timedelta(milliseconds=1), 'CPU-A', 3, 100, category='CPU'),
            order('at-end', AFTER_PERIOD, 'CPU-A', 1, 1100, category='CPU'),
            order('before', FIRST_MIDNIGHT - timedelta(milliseconds=1), 'RAM-A', 1, 900),
            order('cancelled', FIRST_MIDNIGHT, 'RAM-A', 1, 3000, status='Đã hủy'),
        ])
        await self.db.products.insert_one({'sku': 'CPU-A', 'price': 100})

        overview, categories, top = await self.reports(PERIOD)
        self.assertEqual(overview['total_revenue'], 580)
        self.assertEqual(categories, [
            {'name': 'CPU', 'revenue': 500, 'quantity': 5},
            {'name': 'Chưa phân loại (đơn cũ)', 'revenue': 80, 'quantity': 1},
        ])
        self.assertEqual(top, [
            {'sku': 'CPU-A', 'name': 'CPU-A', 'total_quantity_sold': 5, 'total_revenue': 500},
            {'sku': 'RAM-A', 'name': 'RAM-A', 'total_quantity_sold': 1, 'total_revenue': 80},
        ])
        await self.db.products.update_one({'sku': 'CPU-A'}, {'$set': {'price': 2000}})
        self.assertEqual(await self.reports(PERIOD), [overview, categories, top])

        empty, empty_categories, empty_top = await self.reports({'start_date': '2026-02-01', 'end_date': '2026-02-01'})
        self.assertEqual((empty['total_revenue'], empty_categories, empty_top), (0, [], []))
        old = await self.report('overview', prefix='/api/v1/analytics/')
        self.assertEqual(old.status_code, 200)
        self.assertEqual(old.json()['total_revenue'], 2580)

    async def test_bad_dates_permissions_and_migration_error(self):
        customer = await self.create_account('customer')
        await self.db.orders.insert_one(order('cancelled-legacy', '2026-01-06T01:00:00+07:00', 'RAM-A', 3, 80, status='Đã hủy'))
        summary, _, _ = await self.reports(PERIOD)
        self.assertEqual(summary['total_revenue'], 0)
        await self.db.orders.insert_one(order('delivered-legacy', '2026-01-06T01:00:00+07:00', 'RAM-A', 2, 80))

        for name in REPORTS:
            with self.subTest(report=name):
                self.assertEqual((await self.report(name, PERIOD, headers=customer)).status_code, 403)
                reversed_dates = await self.report(name, {'start_date': PERIOD['end_date'], 'end_date': PERIOD['start_date']})
                self.assertEqual(reversed_dates.status_code, 422)
                self.assertIn('Ngày kết thúc', reversed_dates.json()['detail'])
                dated = await self.report(name, PERIOD)
                self.assertEqual(dated.status_code, 409)
                self.assertIn('migrate_order_dates.py', dated.json()['detail'])

        summary, categories, top = await self.reports(None)
        self.assertEqual((summary['total_revenue'], categories[0]['revenue'], top[0]['total_revenue']), (160, 160, 160))
