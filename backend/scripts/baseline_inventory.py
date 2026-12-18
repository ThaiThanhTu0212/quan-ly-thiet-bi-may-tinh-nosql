"""Review old stock, then optionally establish a transactional cutover balance per SKU."""
import argparse
import sys
from pathlib import Path
from hashlib import sha256

from pymongo import MongoClient
from pymongo.errors import PyMongoError
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import settings
from app.models.inventory import InventoryMovement, MAX_QUANTITY
from app.services.inventory import new_baseline_timestamp
from database.inventory_schema import create_inventory_indexes


def baseline_one(db, product_id, session):
    p = db.products.find_one({'_id': product_id}, session=session)
    if p is None or p.get('inventory_ledger_version') == 1:
        return False
    stock = p.get('stock')
    if type(stock) is not int or not 0 <= stock <= MAX_QUANTITY:
        raise ValueError('Invalid legacy stock; manual review required')
    existing = db.inventory_movements.find_one({'sku': p['sku'], 'movement_type': 'opening'}, session=session)
    latest = None if existing else db.inventory_movements.find_one(
        {'sku': p['sku']}, {'created_at': 1}, sort=[('created_at', -1)], session=session)
    baseline_at = existing['created_at'] if existing else new_baseline_timestamp(latest)
    db.products.update_one({'_id': p['_id']}, {'$set': {'inventory_ledger_version': 1,
        'inventory_baseline_at': baseline_at}}, session=session)
    if stock > 0 and existing is None:
        db.inventory_movements.insert_one(InventoryMovement(
            sku=p['sku'], quantity_delta=stock, movement_type='opening', actor_id='system:inventory-transition',
            reason='Số dư chuyển đổi tại thời điểm bắt đầu theo dõi; không phục dựng giao dịch cũ.',
            request_id='opening_' + sha256(p['sku'].encode()).hexdigest(), created_at=baseline_at
        ).model_dump(), session=session)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--maintenance-ack', action='store_true')
    args = parser.parse_args()
    if args.apply and not args.maintenance_ack:
        parser.error('--apply requires --maintenance-ack; back up products and ledger first')
    try:
        with MongoClient(settings.MONGODB_URI, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000) as client:
            client.admin.command('ping')
            db = client[settings.DB_NAME]
            products = list(db.products.find({'inventory_ledger_version': {'$ne': 1}}, {'sku': 1, 'stock': 1}))
            invalid = [str(p['_id']) for p in products if type(p.get('stock')) is not int or not 0 <= p['stock'] <= MAX_QUANTITY]
            print({'mode': 'apply' if args.apply else 'dry-run', 'planned': len(products), 'invalid_ids': invalid})
            if invalid: return 1
            if args.apply:
                create_inventory_indexes(db)
                count = 0
                for p in products:
                    with client.start_session() as session:
                        count += bool(session.with_transaction(lambda s: baseline_one(db, p['_id'], s),
                                                              read_concern=ReadConcern('snapshot'), write_concern=WriteConcern('majority')))
                print({'baselined': count})
            return 0
    except (PyMongoError, ValueError):
        print('Baseline unavailable; check database and legacy stock.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
