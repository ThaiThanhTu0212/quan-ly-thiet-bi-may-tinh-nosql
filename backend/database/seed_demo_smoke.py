"""Prepare a fresh demo database for the integrated QA-03 walkthrough."""

import argparse
import os
from datetime import datetime, time, timedelta, timezone
from getpass import getpass
from uuid import uuid4

import bcrypt
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from seed import CURRENT_DIR, run_seed


VIETNAM_TIME = timezone(timedelta(hours=7))


def read_password(variable, username):
    value = os.getenv(variable) or getpass(f'Mật khẩu demo cho {username}: ')
    if not 8 <= len(value.encode('utf-8')) <= 72:
        raise SystemExit(f'Mật khẩu demo cho {username} phải có từ 8 đến 72 byte.')
    return value


def demo_address(db):
    province = db.locations.find_one(sort=[('province_id', 1)])
    district = province['districts'][0]
    ward = district['wards'][0]
    return {
        'full_name': 'Khách demo A', 'phone': '0900000000', 'street': '10 Đường Demo',
        'province': province['province_name'], 'district': district['district_name'], 'ward': ward['ward_name'],
    }


def demo_order(db, code, source, account, address, created):
    order = db.orders.find_one({'order_code': source}, {'_id': 0})
    for item in order['items']:
        product = db.products.find_one({'sku': item['sku']}, {'category': 1})
        item['category'] = product['category']
    order.update({
        'order_code': code, 'user_id': str(account['_id']), 'customer_email': account['email'],
        'shipping_address': address, 'schema_version': 2,
        'total_amount': sum(item['quantity'] * item['unit_price'] for item in order['items']),
        'dates': {'created_at': created, 'paid_at': created if order['status'] == 'Đã giao' else None,
                  'cancelled_at': created if order['status'] == 'Đã hủy' else None},
    })
    return order


def seed_demo(db, password_a, password_b):
    address = demo_address(db)
    address_id = uuid4().hex
    customers = []
    for username, name, password in [('qa03_a', 'Khách demo A', password_a), ('qa03_b', 'Khách demo B', password_b)]:
        customers.append({
            'username': username, 'full_name': name, 'email': username + '@example.com', 'role': 'customer',
            'password_hash': bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8'), 'cart': [],
        })
    customer_a, _ = customers
    customer_a['addresses'] = [{**address, 'id': address_id, 'label': 'Địa chỉ demo'}]
    customer_a['default_address_id'] = address_id
    db.users.insert_many(customers)

    day = datetime.now(VIETNAM_TIME).date()
    created = datetime.combine(day, time.min, VIETNAM_TIME)
    db.orders.insert_many([
        demo_order(db, 'QA03-IN', 'DH002', customer_a, address, created),
        demo_order(db, 'QA03-CANCELLED', 'DH006', customer_a, address, created),
    ])
    print(f'Ngày báo cáo QA-03 (giờ Việt Nam): {day.isoformat()}')
    print('Đơn mẫu: QA03-IN đã giao, DH002 đã giao ngoài kỳ, QA03-CANCELLED đã hủy trong kỳ.')
    print('Tài khoản demo: admin, qa03_a, qa03_b.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, help='Tên database demo mới và chưa có collection')
    args = parser.parse_args()

    load_dotenv(CURRENT_DIR.parent / '.env')
    uri = os.getenv('MONGODB_URI')
    if not uri:
        raise SystemExit('Cần cấu hình MONGODB_URI của MongoDB demo trước khi seed.')

    try:
        with MongoClient(uri, serverSelectionTimeoutMS=5000) as client:
            server = client.admin.command('hello')
            if not server.get('setName') and server.get('msg') != 'isdbgrid':
                raise SystemExit('Luồng đặt đơn demo cần MongoDB replica set hoặc Atlas.')
            db = client[args.db]
            if db.list_collection_names():
                raise SystemExit('Database đã có collection. Hãy chọn một database demo mới.')

            os.environ['SEED_ADMIN_PASSWORD'] = read_password('SEED_ADMIN_PASSWORD', 'admin')
            password_a = read_password('DEMO_CUSTOMER_A_PASSWORD', 'qa03_a')
            password_b = read_password('DEMO_CUSTOMER_B_PASSWORD', 'qa03_b')
            os.environ['DB_NAME'] = args.db
            run_seed()
            seed_demo(db, password_a, password_b)
    except PyMongoError as error:
        raise SystemExit(f'Không thể chuẩn bị dữ liệu demo: {type(error).__name__}.') from None


if __name__ == '__main__':
    main()
