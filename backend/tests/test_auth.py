import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pymongo.errors import ConfigurationError, DuplicateKeyError

from app.routers import auth
from tests.inventory_memory import MemoryDatabase
from tests.test_inventory_api import AsgiClient


class AuthFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_registration_login_and_cookie_session(self):
        db = MemoryDatabase()
        client = AsgiClient()
        password = 'test-account-123'
        body = {'username': 'DemoBuyer', 'email': 'Buyer@example.com', 'password': password,
                'full_name': 'Demo Buyer'}
        with patch.object(auth, 'get_database', return_value=db):
            registered = await client.post('/api/v1/auth/register', json=body)
            self.assertEqual(registered.status_code, 201, registered.text)
            self.assertEqual(registered.json()['role'], 'customer')
            self.assertNotIn('password_hash', registered.json())
            self.assertNotEqual(db.data['users'][0]['password_hash'], password)

            for identity in (' DEMOBUYER ', 'BUYER@example.com'):
                logged_in = await client.post('/api/v1/auth/login', params={'cookie_only': 'true'},
                                              json={'username': identity, 'password': password})
                self.assertEqual(logged_in.status_code, 200, logged_in.text)
                self.assertNotIn('access_token', logged_in.json())
                cookie = logged_in.headers[b'set-cookie'].decode()
                self.assertIn('HttpOnly', cookie)
                profile = await client.get('/api/v1/auth/me', headers={'Cookie': cookie.split(';', 1)[0]})
                self.assertEqual(profile.status_code, 200, profile.text)
                self.assertEqual(profile.json()['id'], registered.json()['id'])

            denied = await client.post('/api/v1/auth/login', json={'username': body['username'], 'password': 'wrong'})
            self.assertEqual(denied.status_code, 401)
            db.data['users'][0]['password_hash'] = None
            invalid_hash = await client.post('/api/v1/auth/login', json=body)
            self.assertEqual(invalid_hash.status_code, 401)

    async def test_duplicate_registration_returns_conflict(self):
        async def duplicate(_user):
            raise DuplicateKeyError('duplicate')

        with patch.object(auth, 'get_database', return_value=SimpleNamespace(users=SimpleNamespace(insert_one=duplicate))):
            response = await AsgiClient().post('/api/v1/auth/register', json={
                'username': 'buyer', 'email': 'buyer@example.com', 'password': 'test-account-123', 'full_name': 'Buyer',
            })
        self.assertEqual(response.status_code, 409)

    async def test_dns_error_returns_safe_503(self):
        with patch.object(auth, 'get_database', side_effect=ConfigurationError('private connection details')):
            response = await AsgiClient().post('/api/v1/auth/login', json={'username': 'buyer', 'password': 'password'})
        self.assertEqual(response.status_code, 503)
        self.assertIn('DNS', response.json()['detail'])
        self.assertNotIn('private connection details', response.text)
